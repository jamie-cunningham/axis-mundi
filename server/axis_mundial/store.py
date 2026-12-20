"""Persistence behind a small interface, with a SQLite implementation.

`World` talks to a `Store` only through plain records (dicts), so another
backend (Postgres with JSONB, say) can replace SQLite without any game code
changing. Each world change commits in one transaction.

A record is `{"id", "kind", "name", "token", "data"}` where `data` is a
JSON-able dict (location, resources, containers, components...). World state
(location state, scheduled jobs) is a key/value table of JSON values.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Protocol


class Store(Protocol):
    """What the world needs from storage."""

    def load(self, entity_id: str) -> dict | None: ...

    def by_token(self, token: str) -> dict | None: ...

    def name_taken(self, name: str) -> bool: ...

    def npcs(self) -> list[dict]:
        """Every record without a login token (loaded at startup)."""
        ...

    def load_world(self) -> dict[str, Any]: ...

    def commit(self, entities: list[dict], removed: list[str], world: dict[str, Any]) -> None:
        """Save entity records, delete removed ids and set world keys, atomically."""
        ...


class SqliteStore:
    """SQLite storage: one row per entity (JSON data), one per world key.

    Args:
        path: database file, or ":memory:" for tests.
    """

    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(
                """
                CREATE TABLE IF NOT EXISTS entities (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    name TEXT NOT NULL,
                    player_name TEXT UNIQUE COLLATE NOCASE,
                    token TEXT UNIQUE,
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS world (key TEXT PRIMARY KEY, data TEXT NOT NULL);
                """
            )
            self._db.commit()

    def _row(self, sql: str, arg: str) -> dict | None:
        with self._lock:
            row = self._db.execute(sql, (arg,)).fetchone()
        return self._record(row) if row else None

    @staticmethod
    def _record(row: tuple) -> dict:
        id_, kind, name, token, data = row
        return {"id": id_, "kind": kind, "name": name, "token": token, "data": json.loads(data)}

    def load(self, entity_id: str) -> dict | None:
        return self._row("SELECT id, kind, name, token, data FROM entities WHERE id = ?", entity_id)

    def by_token(self, token: str) -> dict | None:
        return self._row("SELECT id, kind, name, token, data FROM entities WHERE token = ?", token)

    def name_taken(self, name: str) -> bool:
        with self._lock:
            sql = "SELECT 1 FROM entities WHERE player_name = ?"
            return self._db.execute(sql, (name,)).fetchone() is not None

    def npcs(self) -> list[dict]:
        with self._lock:
            sql = "SELECT id, kind, name, token, data FROM entities WHERE token IS NULL"
            rows = self._db.execute(sql).fetchall()
        return [self._record(r) for r in rows]

    def load_world(self) -> dict[str, Any]:
        with self._lock:
            rows = self._db.execute("SELECT key, data FROM world").fetchall()
        return {k: json.loads(v) for k, v in rows}

    def commit(self, entities: list[dict], removed: list[str], world: dict[str, Any]) -> None:
        with self._lock, self._db:
            for r in entities:
                self._db.execute(
                    "INSERT INTO entities (id, kind, name, player_name, token, data) "
                    "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
                    "kind = excluded.kind, name = excluded.name, data = excluded.data",
                    (
                        r["id"],
                        r["kind"],
                        r["name"],
                        r["name"] if r["token"] else None,
                        r["token"],
                        json.dumps(r["data"]),
                    ),
                )
            for i in removed:
                self._db.execute("DELETE FROM entities WHERE id = ?", (i,))
            for k, v in world.items():
                self._db.execute(
                    "INSERT INTO world (key, data) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET data = excluded.data",
                    (k, json.dumps(v)),
                )
