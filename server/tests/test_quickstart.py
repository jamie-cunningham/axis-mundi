"""The docs quickstart (examples/quickstart) must keep working."""

import importlib.util
import random
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from axis_mundial.app import create_app
from axis_mundial.store import Store

PATH = Path(__file__).parents[2] / "examples" / "quickstart" / "game.py"


def load():
    spec = importlib.util.spec_from_file_location("quickstart_game", PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["quickstart_game"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_quickstart_plays(clock):
    q = load()
    game = q.Quickstart(
        q.load_content(q.DATA), Store(":memory:", q.Hero), clock=clock, rng=random.Random(0)
    )
    client = TestClient(create_app(game=game, extend=q.routes))
    r = client.post("/api/register", json={"name": "Ada"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    s = r.json()["state"]
    assert s["title"] == "Level 1" and s["max_hp"] == 60 and s["inventory"] == {"bandage": 2}
    for _ in range(2):
        s = client.post("/api/train", headers=h).json()
    assert s["level"] == 2 and s["max_hp"] == 70
    assert client.post("/api/travel", json={"to": "field"}, headers=h).status_code == 200
    assert client.post("/api/train", headers=h).status_code == 400  # no training here
    assert client.post("/api/explore", headers=h).status_code == 200
