"""Importing 0.1 character saves."""

import json
import sqlite3

from arena_game import ARENA, arena_systems

from axis_mundial.kits.flow import Kit
from axis_mundial.migrate import legacy_records, migrate_legacy
from axis_mundial.store import SqliteStore
from axis_mundial.testing import FakeClock, make_world


def old_save(path, **fields):
    rec = {
        "id": "abc",
        "name": "Ada",
        "token": "tok",
        "hp": 20,
        "energy": 7,
        "location": "forge",
        "inventory": {"ore": 3, "gone": 1},
        "haul": {"coal": 2},
        "kit": ["strike"],
        "last_tick": 999_000.0,
        "log": ["one", "two"],
        "log_count": 2,
    } | fields
    db = sqlite3.connect(str(path))
    db.execute("CREATE TABLE players (id TEXT PRIMARY KEY, name TEXT, token TEXT, data TEXT)")
    db.execute(
        "INSERT INTO players VALUES (?, ?, ?, ?)",
        (rec["id"], rec["name"], rec["token"], json.dumps(rec)),
    )
    db.commit()
    db.close()


def test_import_in_the_same_file(tmp_path):
    path = tmp_path / "game.db"
    old_save(path)
    world = make_world(arena_systems(), ARENA, clock=FakeClock(), store=SqliteStore(path))

    def convert(old, e):
        e.components[Kit.key] = Kit(techniques=old["kit"])

    n = migrate_legacy(
        world,
        path,
        convert,
        resources={"hp": "hp", "energy": "stamina"},
        containers={"inventory": "bag", "haul": "bag"},
    )
    assert n == 1
    e = world.by_token("tok")
    assert e.id == "abc" and e.name == "Ada" and e.location == "forge"
    assert e.resources == {"hp": 20.0, "stamina": 7.0}
    assert e.containers == {"bag": {"ore": 3, "coal": 2}}  # unknown items dropped
    assert e.journal == ["one", "two"] and e.journal_count == 2
    assert e.get(Kit).techniques == ["strike"]
    assert legacy_records(path) == []  # renamed: a second run does nothing
    assert migrate_legacy(world, path) == 0

    again = make_world(arena_systems(), ARENA, clock=FakeClock(), store=SqliteStore(path))
    assert again.by_token("tok").get(Kit).techniques == ["strike"]


def test_convert_can_skip_and_fix_locations(tmp_path):
    path = tmp_path / "old.db"
    old_save(path, location="removed_zone")
    world = make_world(arena_systems(), ARENA)
    assert migrate_legacy(world, path, lambda old, e: False, rename=False) == 0
    assert migrate_legacy(world, path, rename=False) == 1
    assert world.get("abc").location == "yard"
