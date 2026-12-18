"""Search orchestration: harvest model details, match against user spools, rank."""
from __future__ import annotations

import threading
import time
import uuid
from typing import Dict, List, Optional, Sequence

from . import imaging
from .color import is_hex, unique_colors
from .db import Cache
from .matching import match_palette
from .sources.base import ModelRecord
from .sources.makerworld import MakerWorldSource
from .sources.printables import PrintablesSource

DEFAULT_KEYWORDS = [
    "multicolor",
    "multi color",
    "mmu",
    "ams",
    "multicolour",
    "multimaterial",
]

COMPLEXITY_SUPPORT = {
    True: "需要支撑",
    False: "无需支撑",
    None: "支撑未知",
}


class SearchService:
    def __init__(self, cache: Optional[Cache] = None) -> None:
        self.cache = cache or Cache()
        self.sources = {
            "printables": PrintablesSource(),
            "makerworld": MakerWorldSource(),
        }
        self._harvest_lock = threading.Lock()
        self._job: Dict[str, dict] = {}

    # -- harvesting ---------------------------------------------------------

    def _get_or_build(self, source_name: str, model_id: str) -> Optional[ModelRecord]:
        cached = self.cache.get_model(source_name, model_id)
        if cached:
            record = ModelRecord.from_dict(cached)
            if record.profiles:
                return record
        source = self.sources.get(source_name)
        if not source:
            return None
        try:
            record = source.detail(model_id)
        except Exception as exc:  # network / browser failures
            record = None
            self._note_error(source_name, "detail %s: %s" % (model_id, exc))
        if record and record.profiles:
            self.cache.put_model(source_name, record.model_id, record.to_dict())
        return record

    def _note_error(self, source: str, message: str) -> None:
        job = self._job.get("current")
        if job is not None:
            job.setdefault("errors", []).append({"source": source, "message": message})

    def harvest(
        self,
        keywords: Optional[Sequence[str]] = None,
        sources: Optional[Sequence[str]] = None,
        per_keyword: int = 30,
        target_per_source: int = 60,
    ) -> dict:
        """Fetch and cache model details. Blocking; the API runs it in a thread."""
        keywords = list(keywords or DEFAULT_KEYWORDS)
        sources = [s for s in (sources or list(self.sources)) if s in self.sources]
        job_id = uuid.uuid4().hex[:12]
        job = {
            "id": job_id,
            "status": "running",
            "started_at": time.time(),
            "finished_at": None,
            "per_source": {s: {"candidates": 0, "with_colors": 0, "errors": 0} for s in sources},
            "errors": [],
            "keywords": keywords,
        }
        self._job["current"] = job
        self._job[job_id] = job
        try:
            for source_name in sources:
                source = self.sources[source_name]
                seen: List[str] = []
                for keyword in keywords:
                    if self._with_colors(source_name) >= target_per_source:
                        break
                    try:
                        hits = source.search(keyword, limit=per_keyword)
                    except Exception as exc:
                        job["errors"].append({"source": source_name, "message": "search %r: %s" % (keyword, exc)})
                        continue
                    for hit in hits:
                        model_id = str(hit.get("id") or "")
                        if model_id and model_id not in seen:
                            seen.append(model_id)
                    job["per_source"][source_name]["candidates"] = len(seen)
                    # resolve details as we go so we can stop as soon as we have enough
                    for model_id in seen:
                        if self._with_colors(source_name) >= target_per_source:
                            break
                        record = self._get_or_build(source_name, model_id)
                        if record and record.profiles:
                            job["per_source"][source_name]["with_colors"] = self._with_colors(source_name)
                        else:
                            job["per_source"][source_name]["errors"] += 1
            job["status"] = "done"
        except Exception as exc:  # pragma: no cover - defensive
            job["status"] = "failed"
            job["errors"].append({"source": "*", "message": str(exc)})
        finally:
            job["finished_at"] = time.time()
        return job

    def _with_colors(self, source_name: str) -> int:
        stats = self.cache.stats()
        return int(stats["models_by_source"].get(source_name, 0))

    def start_harvest(self, **kwargs) -> dict:
        with self._harvest_lock:
            current = self._job.get("current")
            if current and current["status"] == "running":
                return current
            thread = threading.Thread(target=self.harvest, kwargs=kwargs, daemon=True)
            thread.start()
            time.sleep(0.05)
            return self._job["current"]

    def harvest_status(self, job_id: Optional[str] = None) -> Optional[dict]:
        if job_id:
            return self._job.get(job_id)
        return self._job.get("current")

    # -- search -------------------------------------------------------------

    def search(
        self,
        spools: Sequence[str],
        sources: Optional[Sequence[str]] = None,
        mode: str = "fit",
        max_delta_e: float = 30.0,
        max_minutes: Optional[float] = None,
        exclude_support: bool = False,
        sort: str = "easiest",
        min_colors: int = 2,
        limit: int = 120,
    ) -> dict:
        spool_colors = unique_colors([c for c in spools if is_hex(c)], threshold=2.0)
        spool_count = len(spool_colors)
        if spool_count == 0:
            return {"results": [], "spool_count": 0, "candidates": 0, "filtered": 0}
        sources = [s for s in (sources or list(self.sources)) if s in self.sources]
        candidates = self._load_candidates(sources)
        results = []
        filtered_count = 0
        for record in candidates:
            best = self._best_profile(
                record, spool_colors, mode, max_delta_e, max_minutes, exclude_support, min_colors
            )
            if not best:
                filtered_count += 1
                continue
            results.append(best)
        reverse_time = sort == "fastest"
        if sort == "fastest":
            results.sort(key=lambda r: (r["print_minutes"] if r["print_minutes"] is not None else 1e9, r["avg_delta_e"]))
        elif sort == "closest":
            results.sort(key=lambda r: (r["max_delta_e"], r["avg_delta_e"]))
        else:  # easiest
            results.sort(key=lambda r: (r["avg_delta_e"], r["print_minutes"] if r["print_minutes"] is not None else 1e9))
        return {
            "results": results[:limit],
            "spool_count": spool_count,
            "candidates": len(candidates),
            "filtered": filtered_count,
            "returned": len(results[:limit]),
        }

    def _load_candidates(self, sources: Sequence[str]) -> List[ModelRecord]:
        records: List[ModelRecord] = []
        with self.cache._lock:
            rows = self.cache._conn.execute(
                "SELECT payload FROM model_cache WHERE source IN (%s)" % ",".join("?" * len(sources)),
                tuple(sources),
            ).fetchall()
        for (payload,) in rows:
            import json

            data = json.loads(payload)
            record = ModelRecord.from_dict(data)
            if record.profiles:
                records.append(record)
        return records

    def _best_profile(
        self,
        record: ModelRecord,
        spool_colors: Sequence[str],
        mode: str,
        max_delta_e: float,
        max_minutes: Optional[float],
        exclude_support: bool,
        min_colors: int = 1,
    ) -> Optional[dict]:
        spool_count = len(spool_colors)
        best = None
        for profile in record.profiles:
            color_count = len(profile.colors)
            if color_count == 0 or color_count > spool_count or color_count < min_colors:
                continue
            if mode == "exact" and color_count != spool_count:
                continue
            if exclude_support and profile.needs_support is True:
                continue
            if max_minutes is not None and profile.print_minutes is not None and profile.print_minutes > max_minutes:
                continue
            match = match_palette(spool_colors, profile.colors)
            if not match:
                continue
            if float(match["avg_delta_e"]) > max_delta_e:
                continue
            item = {
                "source": record.source,
                "model_id": record.model_id,
                "title": record.title,
                "url": record.url,
                "thumb": record.thumb,
                "license": record.license,
                "color_count": color_count,
                "colors": profile.colors,
                "profile_title": profile.title,
                "color_source": profile.color_source,
                "print_minutes": profile.print_minutes,
                "weight_g": profile.weight_g,
                "material": profile.material,
                "needs_support": profile.needs_support,
                "avg_delta_e": match["avg_delta_e"],
                "max_delta_e": match["max_delta_e"],
                "mapping": match["mapping"],
                "within_spools": True,
                "complexity": self._complexity_label(
                    color_count, profile.print_minutes, profile.needs_support
                ),
            }
            if best is None or self._beats(item, best):
                best = item
        return best

    @staticmethod
    def _beats(item: dict, current: dict) -> bool:
        return (item["avg_delta_e"], item["print_minutes"] or 1e9) < (
            current["avg_delta_e"],
            current["print_minutes"] or 1e9,
        )

    @staticmethod
    def _complexity_label(color_count: int, minutes: Optional[float], support: Optional[bool]) -> str:
        parts = ["%d 色" % color_count]
        if minutes:
            hours = minutes / 60.0
            parts.append(("%.1f 小时" % hours) if hours < 10 else ("%d 小时" % round(hours)))
        else:
            parts.append("时长未知")
        parts.append(COMPLEXITY_SUPPORT.get(support, "支撑未知"))
        return " / ".join(parts)
