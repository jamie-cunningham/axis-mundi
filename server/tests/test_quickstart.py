"""The docs quickstart (examples/quickstart) must keep working."""

import importlib.util
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from axis_mundial.app import create_app
from axis_mundial.testing import FakeClock, make_world

PATH = Path(__file__).parents[2] / "examples" / "quickstart" / "game.py"


def load():
    spec = importlib.util.spec_from_file_location("quickstart_game", PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["quickstart_game"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_quickstart_plays():
    q = load()
    clock = FakeClock()
    world = make_world([q.Explore(), q.LootKit(), q.Haul(), q.Training()], q.DATA, clock=clock)
    c = TestClient(create_app(world, tick=False))
    r = c.post("/api/register", json={"name": "Ada"}).json()
    h = {"Authorization": f"Bearer {r['token']}"}
    v = r["view"]
    assert v["you"]["resources"]["hp"]["max"] == 60 and v["you"]["containers"]["bag"] == {
        "bandage": 2
    }
    for _ in range(2):
        v = c.post("/api/act", json={"action": "train"}, headers=h).json()["view"]
    assert v["systems"]["training"]["level"] == 2 and v["you"]["resources"]["hp"]["max"] == 70
    assert c.post("/api/act", json={"text": "go field"}, headers=h).status_code == 200
    assert c.post("/api/act", json={"action": "train"}, headers=h).status_code == 400
    v = c.post("/api/act", json={"action": "explore"}, headers=h).json()["view"]
    assert v["you"]["resources"]["stamina"]["value"] == 30 - 10 - 2
    clock.advance(600)
    v = c.post("/api/act", json={"text": "go village"}, headers=h).json()["view"]
    assert v["you"]["resources"]["stamina"]["value"] == 28
    assert v["you"]["containers"]["haul"] == {}
