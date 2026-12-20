"""Core instances: lifecycle, locking, controllers, clocks, recovery."""

import pytest
from arena_game import ARENA, Adder, arena_systems

from axis_mundial.store import SqliteStore
from axis_mundial.testing import FakeClock, Player, make_world, run_for


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def world(clock):
    return make_world(arena_systems(), ARENA, clock=clock, seed=3)


def seen(world, name):
    return [e for e in world.by_name["body"].seen if e.name == name]


def test_open_act_close(world):
    ada = Player.join(world, "Ada")
    assert ada.act("tally").ok
    inst = ada.instance()
    assert inst["kind"] == "tally" and inst["view"] == {"count": 0}
    assert [a["action"] for a in inst["affordances"]] == ["add"]
    assert ada.entity.containers["bag"]["coal"] == 1  # open() took one
    assert seen(world, "instance.opened")[0].actor == ada.id

    assert ada.act("add", n=1).ok
    assert not ada.act("add", n=0).ok  # the instance refuses
    assert ada.act("add", n=2).ok
    assert ada.instance() is None
    assert ada.entity.containers["bag"]["ore"] == 4 + 3
    closed = seen(world, "instance.closed")[0]
    assert closed.data["outcome"] == "done"

    ups = ada.updates()
    assert ups[0]["view"] == {"count": 0} and not ups[0]["closed"]
    assert ups[1]["events"][0]["type"] == "added"
    assert ups[-1]["closed"] and ups[-1]["outcome"] == "done"


def test_locked_while_inside(world):
    ada = Player.join(world, "Ada")
    bo = Player.join(world, "Bo")
    ada.act("tally")
    r = ada.act("go", "forge")
    assert not r.ok and "finish" in r.error
    assert ada.act("say", text="busy!").ok  # chat is allowed
    assert "busy!" in bo.texts()
    names = {a["action"] for a in ada.view()["affordances"]}
    assert names <= {"say", "whisper"}
    # someone already inside can't be pulled into another instance
    r = bo.act("tally", ada.id)
    assert not r.ok and "busy" in r.error
    assert bo.instance() is None


def test_typed_commands_match_instance_buttons(world):
    ada = Player.join(world, "Ada")
    ada.act("tally")
    assert ada.type("add").ok
    assert ada.instance()["view"]["count"] == 1


def test_controllers_act_after_each_command(world):
    ada = Player.join(world, "Ada")
    ada.act("tally")
    inst = world.instance_of(ada.id)
    inst.controllers["helper"] = Adder()
    ada.act("add", n=1)  # ada 1, helper 1
    assert world.instance_of(ada.id).count == 2


def test_ticking_instance(world, clock):
    ada = Player.join(world, "Ada")
    ada.act("clock")
    run_for(world, clock, 2.5)
    assert ada.instance() is not None
    run_for(world, clock, 1.0)
    assert ada.instance() is None
    tocks = [e for u in ada.updates() for e in u["events"] if e["type"] == "tock"]
    assert len(tocks) == 3
    assert seen(world, "instance.closed")[0].data["outcome"] == "rang"


def test_idle_instances_are_abandoned(world, clock):
    ada = Player.join(world, "Ada")
    ada.act("tally")
    run_for(world, clock, 61, step=1.0)
    assert ada.instance() is None
    assert seen(world, "instance.closed")[0].data["outcome"] == "abandoned"


def test_time_inside_is_not_caught_up(world, clock):
    ada = Player.join(world, "Ada")
    world.get(ada.id).resources["stamina"] = 10.0  # (poke the cache for the test)
    ada.act("tally")
    clock.advance(20)
    ada.view()
    assert world.get(ada.id).resources["stamina"] == 10.0
    ada.act("add", n=3)  # closes: the members' clocks restart now
    ada.view()
    assert world.get(ada.id).resources["stamina"] == 10.0
    clock.advance(5)
    assert ada.view()["you"]["resources"]["stamina"]["value"] == 15.0


def test_restart_recovers_open_instances(tmp_path):
    clock = FakeClock()
    path = tmp_path / "w.db"
    w1 = make_world(arena_systems(), ARENA, clock=clock, store=SqliteStore(path))
    ada = Player.join(w1, "Ada")
    ada.act("tally")
    assert w1.get(ada.id).containers["bag"]["coal"] == 1

    w2 = make_world(arena_systems(), ARENA, clock=clock, store=SqliteStore(path))
    assert w2.instance_of(ada.id) is None
    assert w2.get(ada.id).containers["bag"]["coal"] == 2  # recover() refunded it
    assert seen(w2, "instance.closed")[0].data["outcome"] == "abandoned"
    w3 = make_world(arena_systems(), ARENA, clock=clock, store=SqliteStore(path))
    assert w3.get(ada.id).containers["bag"]["coal"] == 2  # only once


def test_catch_up_instances_keep_idle_progress(world, clock):
    ada = Player.join(world, "Ada")
    world.get(ada.id).resources["stamina"] = 10.0
    ada.act("hum")
    clock.advance(5)
    assert ada.view()["you"]["resources"]["stamina"]["value"] == 15.0
    clock.advance(3)
    assert ada.act("hush").ok  # a world action sets the outcome: it closes now
    assert ada.instance() is None
    assert seen(world, "instance.closed")[0].data["outcome"] == "hushed"
    assert world.get(ada.id).resources["stamina"] == 18.0
