"""Printables source (public GraphQL API)."""
from __future__ import annotations

import re
import threading
import time
from typing import List, Optional

import requests

from .. import imaging
from .base import ModelRecord, Profile, looks_like_support

API = "https://api.printables.com/graphql/"
MEDIA = "https://media.printables.com/"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
HEADERS = {
    "accept": "*/*",
    "content-type": "application/json",
    "origin": "https://www.printables.com",
    "referer": "https://www.printables.com/",
    "user-agent": UA,
}

SEARCH_QUERY = """
query SearchModels($query: String!, $limit: Int, $cursor: Int) {
  result: searchPrints3(query: $query, printType: print, limit: $limit, offset: $cursor) {
    items { id name slug mmu printDuration weight image { filePath } license { name } }
    totalCount
  }
}
"""

DETAIL_QUERY = """
query PrintDetail($id: ID!) {
  print(id: $id) {
    id name slug printDuration weight mmu
    license { name }
    tags { name }
    images { filePath }
    gcodes { id name printDuration weight material { name } }
  }
}
"""


class PrintablesSource:
    name = "printables"

    def __init__(self, min_interval: float = 1.1, timeout: int = 30) -> None:
        self._lock = threading.Lock()
        self._last = 0.0
        self._min_interval = min_interval
        self._timeout = timeout
        self._session = requests.Session()
        self._session.headers.update(HEADERS)

    def _query(self, query: str, variables: dict, retries: int = 4) -> Optional[dict]:
        for attempt in range(retries):
            with self._lock:
                wait = self._min_interval - (time.time() - self._last)
                if wait > 0:
                    time.sleep(wait)
                self._last = time.time()
            try:
                resp = self._session.post(
                    API, json={"query": query, "variables": variables}, timeout=self._timeout
                )
            except requests.RequestException:
                time.sleep(1.5 * (attempt + 1))
                continue
            if resp.status_code == 403:
                # Cloudflare challenge — wait and retry
                time.sleep(4.0 * (attempt + 1))
                continue
            if resp.status_code == 200:
                try:
                    data = resp.json()
                except ValueError:
                    time.sleep(2.0)
                    continue
                if "errors" in data:
                    message = str(data["errors"])
                    if "throttled" in message.lower():
                        time.sleep(5.0 * (attempt + 1))
                        continue
                    return None
                return data.get("data")
        return None

    def search(self, keyword: str, limit: int = 20) -> List[dict]:
        data = self._query(SEARCH_QUERY, {"query": keyword, "limit": limit, "cursor": 0})
        if not data:
            return []
        result = data.get("result") or {}
        return result.get("items") or []

    @staticmethod
    def _material_count(gcodes: List[dict]) -> Optional[int]:
        best = None
        for gcode in gcodes:
            name = (gcode.get("name") or "").lower()
            match = re.search(r"([a-z0-9\-+]+(?:,[a-z0-9\-+]+){1,})", name)
            if match:
                count = len(match.group(1).split(","))
                best = count if best is None else max(best, count)
        return best

    def detail(self, model_id: str) -> Optional[ModelRecord]:
        data = self._query(DETAIL_QUERY, {"id": str(model_id)})
        if not data or not data.get("print"):
            return None
        print_data = data["print"]
        images = print_data.get("images") or []
        gcodes = print_data.get("gcodes") or []
        cover_url = MEDIA + images[0]["filePath"] if images else None
        palette = []
        if cover_url:
            try:
                palette = imaging.image_palette(cover_url)
            except Exception:
                palette = []
        colors = [entry["hex"] for entry in palette]
        material_count = self._material_count(gcodes)
        if material_count and len(colors) < material_count:
            # gcode material list confirms more colors than clustering found;
            # pad with the dominant color so the count is not understated.
            while len(colors) < material_count and colors:
                colors.append(colors[0])
        minutes = None
        if print_data.get("printDuration") not in (None, ""):
            try:
                minutes = float(print_data["printDuration"]) * 60.0
            except (TypeError, ValueError):
                minutes = None
        support = looks_like_support(
            print_data.get("name"), " ".join(t.get("name", "") for t in print_data.get("tags") or [])
        )
        profile = Profile(
            profile_id=str(print_data.get("id")),
            title=print_data.get("name") or "",
            colors=colors,
            color_source="image",
            print_minutes=round(minutes, 1) if minutes else None,
            weight_g=float(print_data["weight"]) if print_data.get("weight") else None,
            material=(gcodes[0].get("material") or {}).get("name") if gcodes else None,
            needs_support=support,
        )
        return ModelRecord(
            source=self.name,
            model_id=str(print_data.get("id")),
            title=print_data.get("name") or "",
            url="https://www.printables.com/model/%s-%s"
            % (print_data.get("id"), print_data.get("slug") or ""),
            thumb=cover_url,
            license=(print_data.get("license") or {}).get("name"),
            mmu=print_data.get("mmu"),
            needs_support=support,
            profiles=[profile] if colors else [],
            extra={"gcode_material_count": material_count, "gcode_count": len(gcodes)},
        )
