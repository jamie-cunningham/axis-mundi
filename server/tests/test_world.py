"""The pipeline: checks, effects, events, atomicity, time and persistence."""

import pytest
from conftest import DATA, Level, systems

from axis_mundial import effects as fx
from axis_mundial.context import Context
from axis_mundial.events import Event
from axis_mundial.schema import Component
from axis_mundial.store import SqliteStore
from axis_mundial.system import Refuse, System, action, catch_up, every, guard, on
from axis_mundial.testing import FakeClock, Player, make_world


def test_new_character(ada):
    v = ada.view()
    assert v["protocol"] == 2
    assert v["you"]["resources"]["hp"] == {"value": 60.0, "max": 60.0, "label": "Health"}
    assert v["you"]["containers"] == {"bag": {"potion": 1}, "haul": {}, "bank": {}}
    assert v["you"]["journal"] == ["Ada arrives in the square."]
    assert v["scene"]["id"] == "square" and v["scene"]["exits"][0]["name"] == "Workshop"


def test_names(world, ada):
    with pytest.raises(Refuse) as e:
        world.create_character("ada")
    assert e.value.key == "name.taken"
    with pytest.raises(Refuse):
        world.create_character("x")


def test_affordances_hidden_or_greyed(ada):
    labels = {(a["action"], a["label"]) for a in ada.offers()}
    assert ("go", "Gate") in labels and ("rest", "Rest") in labels
    assert not ada.offers("explore")  # no explore table here: hidden, not greyed
    ada.act("go", "gate")
    ada.act("go", "woods")
    assert ada.offers("explore")[0]["enabled"]
    ada.entity.resources["stamina"] = 0  # direct poke for the test
    offer = ada.offers("explore")[0]
    assert not offer["enabled"] and offer["reason"] == "You don't have enough Stamina."


def test_refusals_change_nothing(ada):
    before = ada.view()
    r = ada.act("go", "woods")
    assert not r.ok and r.error == "You can't get there from here."
    r = ada.act("use", "herb")
    assert not r.ok and r.error == "You can't use that."
    assert ada.view()["you"] == before["you"]
    assert not ada.act("fly").ok


def test_effects_are_atomic(world, ada):
    # Taking two potions when there is one fails at the second effect: the
    # heal from the first must not stick either.
    hp = ada.entity.resources["hp"] = 30
    uow_effects = [fx.ChangeResource(ada.id, "hp", 10), fx.Take(ada.id, "potion", 2)]
    from axis_mundial.world import UnitOfWork

    uow = UnitOfWork(world)
    with pytest.raises(fx.EffectError):
        world.apply(uow, uow_effects)
    assert world.get(ada.id).resources["hp"] == hp


def test_typed_commands(ada, bo):
    assert ada.type("go gate").ok and ada.entity.location == "gate"
    assert ada.type("walk market").ok and ada.entity.location == "square"
    assert ada.type("use potion").ok and ada.entity.count("potion") == 0
    r = ada.type("go moon")
    assert not r.ok and r.error == "You can't go moon."
    assert ada.type("hello everyone").ok  # plain text is room chat
    assert "hello everyone" in bo.texts("chat")


def test_cooldown(ada, clock):
    assert ada.act("rest").ok
    r = ada.act("rest")
    assert not r.ok and r.error == "Not yet: 30s."
    clock.advance(30)
    assert ada.act("rest").ok


def test_catch_up_regen(ada, clock):
    ada.entity.resources["stamina"] = 0
    clock.advance(10)
    assert ada.view()["you"]["resources"]["stamina"]["value"] == 5
    clock.advance(1000)
    assert ada.view()["you"]["resources"]["stamina"]["value"] == 30


def test_resource_max_follows_components(world, ada):
    from axis_mundial.world import UnitOfWork

    uow = UnitOfWork(world)
    world.apply(uow, [fx.Modify(ada.id, Level, {"level": 3})])
    world.commit(uow)
    assert ada.view()["you"]["resources"]["hp"]["max"] == 80


class Calm(Component):
    seconds: float = 0


class Meditate(System):
    components = (Calm,)
    texts = {"meditate.no": "Not while fighting."}

    @catch_up
    def _calm(self, ctx: Context, e, seconds: float):
        c = e.get(Calm)
        if c is not None:
            return [ctx.modify(e, Calm, seconds=c.seconds + seconds)]

    @action("sit")
    def sit(self, ctx: Context):
        return [ctx.attach(ctx.actor, Calm())]

    @on("action.started")
    def _rise(self, ctx: Context, ev: Event):
        if ev.data["action"] != "sit" and ctx.actor.get(Calm):
            return [ctx.detach(ctx.actor, Calm)]

    @guard("go")
    def _no_travel_at_night(self, ctx: Context):
        if ctx.target == "workshop" and ctx.actor.get(Calm) and ctx.actor.get(Calm).seconds > 100:
            raise Refuse("Too sleepy.")


def test_catch_up_handlers_events_and_guards(clock):
    w = make_world([*systems(), Meditate()], DATA, clock=clock)
    ada = Player.join(w, "Ada")
    assert ada.act("sit").ok
    clock.advance(50)
    assert ada.entity.get(Calm) is not None
    ada.view()
    assert ada.entity.get(Calm).seconds == 50
    clock.advance(100)
    r = ada.act("go", "workshop")
    assert not r.ok and r.error == "Too sleepy."
    assert not next(a for a in ada.offers("go") if a["target"] == "workshop")["enabled"]
    assert ada.act("go", "gate").ok  # any other action ends the calm first
    assert ada.entity.get(Calm) is None


class Bells(System):
    rung = 0

    @every(10)
    def _ring(self, ctx: Context):
        Bells.rung += 1

    @action("timer", affordance=False)
    def timer(self, ctx: Context):
        return [ctx.schedule(5, "timer.done", note="tea")]

    @on("timer.done")
    def _done(self, ctx: Context, ev: Event):
        return [ctx.journal(ctx.actor, "Your {note} is ready.", note=ev.data["note"])]


def test_schedule_and_every(clock, tmp_path):
    store = SqliteStore(tmp_path / "w.db")
    w = make_world([*systems(), Bells()], DATA, clock=clock, store=store)
    ada = Player.join(w, "Ada")
    Bells.rung = 0
    assert ada.act("timer").ok
    w.tick()
    assert Bells.rung == 1
    clock.advance(4)
    w.tick()
    assert Bells.rung == 1 and "tea" not in ada.entity.journal[-1]
    # A restart keeps the job.
    w2 = make_world([*systems(), Bells()], DATA, clock=clock, store=store)
    clock.advance(6)
    w2.tick()
    assert w2.get(ada.id).journal[-1] == "Your tea is ready."
    assert Bells.rung == 2


def test_persistence_roundtrip(clock, tmp_path):
    store = SqliteStore(tmp_path / "w.db")
    w = make_world(systems(), DATA, clock=clock, store=store)
    ada = Player.join(w, "Ada")
    ada.act("go", "gate")
    w2 = make_world(systems(), DATA, clock=clock, store=store)
    e = w2.by_token(ada.entity.token)
    assert e.location == "gate" and e.get(Level).level == 1 and e.count("potion") == 1


class LevelV2(Component):
    key = "level"
    version = 2
    rank: int = 1

    @classmethod
    def migrate(cls, data, version):
        return {"rank": data.get("level", 1)}


class Ranks(System):
    components = (LevelV2,)


def test_component_migration_and_unknown_components(clock, tmp_path):
    store = SqliteStore(tmp_path / "w.db")
    w = make_world(systems(), DATA, clock=clock, store=store)
    ada = Player.join(w, "Ada")
    # A build without Vitals but with a v2 "level" component migrates the save...
    w2 = make_world([s for s in systems() if s.name != "brawls"], DATA, clock=clock, store=store)
    assert w2.get(ada.id).get(Level) is not None
    kits = [s for s in systems() if s.name in ("explore", "loot", "haul", "shop", "town")]
    w3 = make_world([*kits, Ranks()], DATA, clock=clock, store=store)
    assert w3.get(ada.id).get(LevelV2).rank == 1
    # ...and a build without the component keeps its data untouched.
    kits = [s for s in systems() if s.name in ("explore", "loot", "haul", "shop", "town")]
    w4 = make_world(kits, DATA, clock=clock, store=store)
    e = w4.get(ada.id)
    assert "level" in e.unknown
    w4.submit(ada.id, "go", "gate", limit=False)
    w5 = make_world(systems(), DATA, clock=clock, store=store)
    assert w5.get(ada.id).get(Level).level == 1


def test_rate_limit(world, ada):
    results = [world.submit(ada.id, "go", "gate" if i % 2 == 0 else "square") for i in range(25)]
    assert not results[-1].ok and results[-1].error == "Slow down."


def test_npcs_are_present_and_persist(clock, tmp_path):
    store = SqliteStore(tmp_path / "w.db")
    w = make_world(systems(), DATA, clock=clock, store=store)
    w.spawn("npc", "Old Man", "square", [Level(level=9)])
    ada = Player.join(w, "Ada")
    bo = Player.join(w, "Bo", connect=False)
    names = [p["name"] for p in ada.view()["scene"]["present"]]
    assert names == ["Old Man"]  # Bo is offline
    w2 = make_world(systems(), DATA, clock=clock, store=store)
    npc = next(w2.get(i) for i in w2.present("square"))
    assert npc.name == "Old Man" and npc.resources == {"hp": 140.0}  # no stamina for npcs
    assert bo.id not in w2.present("square")


def test_location_removed_from_data(clock, tmp_path):
    store = SqliteStore(tmp_path / "w.db")
    w = make_world(systems(), DATA, clock=clock, store=store)
    ada = Player.join(w, "Ada")
    rec = store.load(ada.id)
    rec["data"]["location"] = "atlantis"
    store.commit([rec], [], {})
    w2 = make_world(systems(), DATA, clock=clock, store=store)
    assert w2.get(ada.id).location == "square"


def test_runaway_handlers_are_stopped(clock):
    class Echo(System):
        @on("ping")
        def _ping(self, ctx, ev):
            return [fx.Emit("ping")]

        @action("shout")
        def shout(self, ctx):
            return [fx.Emit("ping")]

    w = make_world([*systems(), Echo()], DATA, clock=clock)
    ada = Player.join(w, "Ada")
    with pytest.raises(RuntimeError):
        ada.act("shout")
    assert FakeClock  # imported for the docs example
