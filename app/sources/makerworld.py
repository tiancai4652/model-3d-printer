"""MakerWorld source.

MakerWorld has no official API and is protected by Cloudflare, so requests are
executed inside a real browser page provided by the local camofox-browser REST
service (http://localhost:9377). The browser holds the Cloudflare clearance.
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Optional
from urllib.parse import quote

import requests

from .base import ModelRecord, Profile, looks_like_support
from ..color import normalize_hex

BASE = "https://makerworld.com"
SEARCH_URL = (
    BASE
    + "/api/v1/search-service/select/design2?orderBy=score&designType=0"
    + "&isFromSearchList=false&keyword={keyword}&limit={limit}&offset={offset}"
)
DETAIL_URL = BASE + "/api/v1/design-service/design/{design_id}"

CAMOFOX_URL = os.environ.get("CAMOFOX_URL", "http://localhost:9377").rstrip("/")
CAMOFOX_USER = os.environ.get("CAMOFOX_USER", "ivy328")
CAMOFOX_SESSION = os.environ.get("CAMOFOX_SESSION", "model3d")

CHALLENGE_MARKERS = ("just a moment", "しばらくお待ちください", "请稍候", "verifying")


class CamofoxError(RuntimeError):
    pass


class CamofoxClient:
    """Thin client over camofox-browser's REST API, driven via page.evaluate."""

    def __init__(self, base: str = CAMOFOX_URL, user: str = CAMOFOX_USER, session: str = CAMOFOX_SESSION) -> None:
        self.base = base
        self.user = user
        self.session = session
        self._lock = threading.Lock()
        self._tab_id: Optional[str] = None

    def _post(self, path: str, payload: dict, timeout: int = 120) -> dict:
        resp = requests.post(self.base + path, json=payload, timeout=timeout)
        if resp.status_code >= 400:
            raise CamofoxError("camofox %s -> %s %s" % (path, resp.status_code, resp.text[:200]))
        return resp.json()

    def _new_tab(self) -> str:
        data = self._post(
            "/tabs",
            {"userId": self.user, "sessionKey": self.session, "url": BASE + "/en"},
            timeout=120,
        )
        tab_id = data.get("tabId")
        if not tab_id:
            raise CamofoxError("camofox did not return a tabId: %r" % data)
        return tab_id

    def _evaluate(self, expression: str) -> str:
        with self._lock:
            if not self._tab_id:
                self._tab_id = self._new_tab()
            try:
                data = self._post(
                    "/tabs/%s/evaluate" % self._tab_id,
                    {"userId": self.user, "expression": expression},
                )
            except CamofoxError:
                # stale tab — recreate once
                self._tab_id = self._new_tab()
                data = self._post(
                    "/tabs/%s/evaluate" % self._tab_id,
                    {"userId": self.user, "expression": expression},
                )
        if not data.get("ok"):
            raise CamofoxError("evaluate failed: %r" % data)
        return data.get("result")

    def _title(self) -> str:
        try:
            return str(self._evaluate("document.title"))
        except CamofoxError:
            return ""

    def ensure_ready(self, timeout: float = 90.0) -> None:
        """Wait until Cloudflare's interstitial is gone (page usable)."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            title = self._title().lower()
            if title and not any(marker in title for marker in CHALLENGE_MARKERS):
                return
            time.sleep(3.0)
        raise CamofoxError("Cloudflare challenge did not clear within %.0fs" % timeout)

    def fetch_json(self, url: str):
        """Run fetch() inside the page and parse JSON. Returns None on failure."""
        expression = (
            "(async () => { try { const r = await fetch(%s, {credentials: 'include'});"
            " const t = await r.text(); if (!r.ok) return JSON.stringify({__error: r.status, body: t.slice(0, 300)});"
            " return t; } catch (e) { return JSON.stringify({__error: 'exception', body: String(e)}); } })()"
            % json.dumps(url)
        )
        raw = self._evaluate(expression)
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return None
        if isinstance(data, dict) and "__error" in data:
            return None
        return data


def _parse_instances(design: dict) -> list:
    profiles = []
    for inst in design.get("instances") or []:
        filaments = inst.get("instanceFilaments") or []
        colors = []
        for f in filaments:
            if f and f.get("color"):
                try:
                    colors.append(normalize_hex(f["color"]))
                except (ValueError, TypeError):
                    continue
        if not colors:
            continue
        minutes = None
        if inst.get("prediction"):
            try:
                minutes = float(inst["prediction"]) / 60.0
            except (TypeError, ValueError):
                minutes = None
        profiles.append(
            Profile(
                profile_id=str(inst.get("id")),
                title=inst.get("title") or "",
                colors=colors,
                color_source="profile",
                print_minutes=round(minutes, 1) if minutes else None,
                weight_g=float(inst["weight"]) if inst.get("weight") else None,
                material=(filaments[0].get("type") if filaments else None),
                needs_support=looks_like_support(inst.get("title")),
            )
        )
    return profiles


class MakerWorldSource:
    name = "makerworld"

    def __init__(self, client: Optional[CamofoxClient] = None) -> None:
        self.client = client or CamofoxClient()

    def search(self, keyword: str, limit: int = 20) -> list:
        self.client.ensure_ready()
        url = SEARCH_URL.format(keyword=quote(keyword), limit=limit, offset=0)
        data = self.client.fetch_json(url)
        if not data:
            return []
        return data.get("hits") or []

    def detail(self, model_id: str) -> Optional[ModelRecord]:
        self.client.ensure_ready()
        design = self.client.fetch_json(DETAIL_URL.format(design_id=model_id))
        if not design or not design.get("id"):
            return None
        profiles = _parse_instances(design)
        creator = (design.get("designCreator") or {}).get("name")
        slug = design.get("slug") or ""
        return ModelRecord(
            source=self.name,
            model_id=str(design.get("id")),
            title=design.get("title") or "",
            url="%s/en/models/%s-%s" % (BASE, design.get("id"), slug),
            thumb=design.get("coverUrl"),
            license=design.get("license"),
            mmu=any(p.material for p in profiles),
            needs_support=looks_like_support(design.get("title")),
            profiles=profiles,
            extra={"creator": creator, "tags": design.get("tags") or []},
        )
