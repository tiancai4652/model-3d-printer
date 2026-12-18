"""SQLite-backed cache for search results, model details and image palettes."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import Any, Optional

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "cache.db")
TTL_SECONDS = int(os.environ.get("CACHE_TTL_SECONDS", str(7 * 24 * 3600)))


class Cache:
    def __init__(self, path: str = DEFAULT_PATH) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init()

    def _init(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS search_cache (
                    source TEXT NOT NULL,
                    keyword TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    fetched_at REAL NOT NULL,
                    PRIMARY KEY (source, keyword)
                );
                CREATE TABLE IF NOT EXISTS model_cache (
                    source TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    fetched_at REAL NOT NULL,
                    PRIMARY KEY (source, model_id)
                );
                CREATE TABLE IF NOT EXISTS image_palette (
                    image_url TEXT NOT NULL PRIMARY KEY,
                    palette TEXT NOT NULL,
                    fetched_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def _get(self, table: str, where: str, args: tuple) -> Optional[Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload, fetched_at FROM %s WHERE %s" % (table, where), args
            ).fetchone()
        if not row:
            return None
        payload, fetched_at = row
        if time.time() - fetched_at > TTL_SECONDS:
            return None
        return json.loads(payload)

    def _put(self, table: str, columns: str, args: tuple) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO %s (%s, fetched_at) VALUES (%s, ?)"
                % (table, columns, ",".join("?" * len(args))),
                args + (time.time(),),
            )
            self._conn.commit()

    # search
    def get_search(self, source: str, keyword: str):
        return self._get("search_cache", "source=? AND keyword=?", (source, keyword))

    def put_search(self, source: str, keyword: str, payload: Any) -> None:
        self._put("search_cache", "source,keyword,payload", (source, keyword, json.dumps(payload)))

    # model detail
    def get_model(self, source: str, model_id: str):
        return self._get("model_cache", "source=? AND model_id=?", (source, model_id))

    def put_model(self, source: str, model_id: str, payload: Any) -> None:
        self._put("model_cache", "source,model_id,payload", (source, model_id, json.dumps(payload)))

    # image palette
    def get_palette(self, image_url: str):
        return self._get("image_palette", "image_url=?", (image_url,))

    def put_palette(self, image_url: str, palette: Any) -> None:
        self._put("image_palette", "image_url,palette", (image_url, json.dumps(palette)))

    def stats(self) -> dict:
        with self._lock:
            models = dict(
                self._conn.execute(
                    "SELECT source, COUNT(*) FROM model_cache GROUP BY source"
                ).fetchall()
            )
            searches = self._conn.execute("SELECT COUNT(*) FROM search_cache").fetchone()[0]
            palettes = self._conn.execute("SELECT COUNT(*) FROM image_palette").fetchone()[0]
        return {"models_by_source": models, "search_entries": searches, "image_palettes": palettes}

    def clear_expired(self) -> int:
        cutoff = time.time() - TTL_SECONDS
        removed = 0
        with self._lock:
            for table in ("search_cache", "model_cache", "image_palette"):
                cur = self._conn.execute("DELETE FROM %s WHERE fetched_at < ?" % table, (cutoff,))
                removed += cur.rowcount
            self._conn.commit()
        return removed
