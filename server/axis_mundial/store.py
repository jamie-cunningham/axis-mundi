"""Tiny SQLite persistence for character records.

Each character is one row holding a JSON blob. That keeps schema churn painless
while a game's design is still moving. The record class is the game's own
`Character` subclass; it needs `id`, `name`, `token`, `to_dict()` and
`from_dict()`.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from .character import Character


class Store:
    def __init__(self, path: str | Path, record: type[Character] = Character):
        self.record = record
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute(
                """CREATE TABLE IF NOT EXISTS players (
                    id TEXT PRIMARY KEY,
                    name TEXT UNIQUE COLLATE NOCASE,
                    token TEXT UNIQUE,
                    data TEXT NOT NULL
                )"""
            )
            self._db.commit()

    def save(self, p: Character) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO players (id, name, token, data) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET data = excluded.data",
                (p.id, p.name, p.token, json.dumps(p.to_dict())),
            )
            self._db.commit()

    def _one(self, sql: str, arg: str) -> Character | None:
        with self._lock:
            row = self._db.execute(sql, (arg,)).fetchone()
        return self.record.from_dict(json.loads(row[0])) if row else None

    def by_token(self, token: str) -> Character | None:
        return self._one("SELECT data FROM players WHERE token = ?", token)

    def by_name(self, name: str) -> Character | None:
        return self._one("SELECT data FROM players WHERE name = ?", name)
