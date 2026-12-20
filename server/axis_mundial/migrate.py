"""Import character saves from axis-mundial 0.1 into a 0.2+ world.

0.1 kept one row per character in a `players` table (`id`, `name`, `token`,
`data` as JSON). 0.2 keeps entities. `migrate_legacy` reads the old rows and
writes one player entity per character, keeping its id and login token so
players stay signed in. It moves the fields every 0.1 character had:

    location, last_tick         -> the entity's own fields
    log, log_count              -> journal, journal_count
    hp, energy                  -> resources named by `resources`
    inventory, haul             -> containers named by `containers`

Everything else (the game's own fields: progression, mastery, kits) is the
game's job: pass `convert(old, entity)`, which may change the entity in
place (attach components, rename locations, set resources) and return False
to skip a record.

The old table is renamed to `players_v01` afterwards, so running the import
again does nothing. Old and new tables can live in the same SQLite file.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .entity import Entity
from .world import UnitOfWork, World

LEGACY_TABLE = "players"
DONE_TABLE = "players_v01"


def legacy_records(path: str | Path) -> list[dict[str, Any]]:
    """The 0.1 character records in a SQLite file ([] if there are none)."""
    if not Path(path).exists():
        return []
    db = sqlite3.connect(str(path))
    try:
        found = db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (LEGACY_TABLE,)
        ).fetchone()
        if not found:
            return []
        return [json.loads(row[0]) for row in db.execute(f"SELECT data FROM {LEGACY_TABLE}")]
    finally:
        db.close()


def migrate_legacy(
    world: World,
    path: str | Path,
    convert: Callable[[dict[str, Any], Entity], bool | None] | None = None,
    *,
    resources: dict[str, str] | None = None,
    containers: dict[str, str] | None = None,
    rename: bool = True,
) -> int:
    """Import 0.1 characters from `path` into `world`. Returns how many.

    Args:
        world: the world to write into (its store saves the entities).
        path: the 0.1 SQLite file (may be the same file as the world's store).
        convert: `fn(old_record, entity)` for the game's own fields. Return
            False to skip the record.
        resources: old pool -> resource name (default `hp` -> `hp`,
            `energy` -> `energy`).
        containers: old bag -> container name (default `inventory` ->
            `bank`, `haul` -> `haul`).
        rename: rename the old table to `players_v01` when done.
    """
    resources = resources if resources is not None else {"hp": "hp", "energy": "energy"}
    containers = containers if containers is not None else {"inventory": "bank", "haul": "haul"}
    records = legacy_records(path)
    uow = UnitOfWork(world)
    count = 0
    for old in records:
        if world._exists(old["id"]):
            continue
        e = Entity(
            id=old["id"],
            kind=world.settings.player_kind,
            name=old["name"],
            token=old["token"],
            location=old.get("location") or world.settings.start,
            last_tick=float(old.get("last_tick") or uow.now),
            containers={c: {} for c in world.settings.containers},
            journal=list(old.get("log", []))[-world.journal_size :],
            journal_count=int(old.get("log_count", 0)),
        )
        for src, dest in resources.items():
            value = old.get(src)
            if isinstance(value, int | float) and value >= 0:
                e.resources[dest] = float(value)
        for src, dest in containers.items():
            for item, qty in (old.get(src) or {}).items():
                if item in world.content.all("items") and qty > 0:
                    bag = e.containers.setdefault(dest, {})
                    bag[item] = bag.get(item, 0) + int(qty)
        if convert is not None and convert(old, e) is False:
            continue
        if e.location not in world.locations:
            e.location = world.settings.start
        for spec in world.resource_specs.values():
            if world._has_resource(e, spec):
                top = world.resource_max(e, spec.name)
                e.resources.setdefault(spec.name, top * spec.start)
                e.resources[spec.name] = min(e.resources[spec.name], top)
        uow.add(e)
        count += 1
    if count:
        world.commit(uow)
    if rename and records:
        db = sqlite3.connect(str(path))
        try:
            db.execute(f"ALTER TABLE {LEGACY_TABLE} RENAME TO {DONE_TABLE}")
            db.commit()
        finally:
            db.close()
    return count
