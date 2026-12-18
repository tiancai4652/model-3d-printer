"""FastAPI app: filament-driven model finder for multicolor printing."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .db import Cache
from .service import DEFAULT_KEYWORDS, SearchService

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"


def resolve_version() -> str:
    for env in ("GIT_SHA", "GIT_COMMIT", "COMMIT_SHA"):
        value = os.environ.get(env)
        if value:
            return value.strip()
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except Exception:
        pass
    version_file = ROOT / "VERSION"
    if version_file.exists():
        return version_file.read_text(encoding="utf-8").strip()
    return "dev"


VERSION = resolve_version()

app = FastAPI(title="U1 Filament Model Finder", version=VERSION)
service = SearchService(Cache())


class Spool(BaseModel):
    color: str = Field(..., description="hex color, e.g. #FF0000")
    material: Optional[str] = None


class SearchRequest(BaseModel):
    spools: List[Spool]
    sources: List[str] = Field(default_factory=lambda: ["printables", "makerworld"])
    mode: str = "fit"  # fit | exact | similar
    max_delta_e: float = 30.0
    max_minutes: Optional[float] = None
    exclude_support: bool = False
    sort: str = "easiest"  # easiest | fastest | closest
    min_colors: int = 2
    limit: int = 120


class HarvestRequest(BaseModel):
    keywords: List[str] = Field(default_factory=DEFAULT_KEYWORDS.copy)
    sources: List[str] = Field(default_factory=lambda: ["printables", "makerworld"])
    per_keyword: int = 30
    target_per_source: int = 60


@app.get("/api/version")
def version() -> dict:
    return {"version": VERSION, "commit": VERSION, "app": "u1-filament-model-finder"}


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "version": VERSION, "cache": service.cache.stats()}


@app.get("/api/stats")
def stats() -> dict:
    return service.cache.stats()


@app.post("/api/search")
def search(req: SearchRequest) -> dict:
    colors = [spool.color for spool in req.spools]
    return service.search(
        spools=colors,
        sources=req.sources,
        mode=req.mode,
        max_delta_e=req.max_delta_e,
        max_minutes=req.max_minutes,
        exclude_support=req.exclude_support,
        sort=req.sort,
        min_colors=req.min_colors,
        limit=req.limit,
    )


@app.post("/api/harvest")
def harvest(req: HarvestRequest) -> dict:
    return service.start_harvest(
        keywords=req.keywords,
        sources=req.sources,
        per_keyword=req.per_keyword,
        target_per_source=req.target_per_source,
    )


@app.get("/api/harvest/status")
def harvest_status(job_id: Optional[str] = None) -> dict:
    job = service.harvest_status(job_id)
    if job is None:
        return {"status": "idle"}
    return job


app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(STATIC / "index.html"))
