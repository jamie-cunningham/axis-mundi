"""The heatcraft kit: a station action and an event-driven batch."""

import pytest
from arena_game import ARENA, arena_systems

from axis_mundial.store import SqliteStore
from axis_mundial.testing import FakeClock, Player, make_world


@pytest.fixture
def world():
    return make_world(arena_systems(), ARENA, seed=2)


@pytest.fixture
def ada(world):
    p = Player.join(world, "Ada")
    p.act("go", "forge")
    return p


def test_only_at_a_station(world):
    bo = Player.join(world, "Bo")
    assert not bo.offers("craft")
    assert not bo.act("craft", ingredients={"ore": 2, "coal": 1}).ok


def test_a_good_batch(world, ada):
    assert ada.offers("craft")
    assert ada.act("craft", ingredients={"ore": 2, "coal": 1}).ok
    assert ada.entity.containers["bag"] == {"ore": 2, "coal": 1}
    v = ada.instance()["view"]
    assert v["recipe"] == "blade" and v["band"] == [55, 75] and v["steps"] == 3
    for move in ("raise", "hold", "hold"):  # drift is 0 in the test data
        assert ada.act("tend", move=move).ok
    assert ada.instance() is None
    assert ada.entity.containers["bag"]["blade"] == 2
    assert "The batch yields 2 Blade." in ada.entity.journal
    done = next(e for e in world.by_name["body"].seen if e.name == "heatcraft.finished")
    assert done.data == {"recipe": "blade", "item": "blade", "qty": 2, "good": 3, "steps": 3}


def test_unknown_mixtures_fail(world, ada):
    ada.act("craft", ingredients={"ore": 1})
    for _ in range(3):
        ada.act("tend", move="hold")
    assert ada.entity.containers["bag"]["slag"] == 1


def test_refusals(world, ada):
    assert not ada.act("craft", ingredients={}).ok
    r = ada.act("craft", ingredients={"ore": 9})
    assert not r.ok and "Ore" in r.error
    ada.act("craft", ingredients={"ore": 1})
    assert not ada.act("tend", move="stir").ok


def test_restart_refunds_ingredients(tmp_path):
    clock = FakeClock()
    store = tmp_path / "w.db"
    w1 = make_world(arena_systems(), ARENA, clock=clock, store=SqliteStore(store))
    ada = Player.join(w1, "Ada")
    ada.act("go", "forge")
    ada.act("craft", ingredients={"ore": 2, "coal": 1})
    w2 = make_world(arena_systems(), ARENA, clock=clock, store=SqliteStore(store))
    assert w2.get(ada.id).containers["bag"] == {"ore": 4, "coal": 2}
