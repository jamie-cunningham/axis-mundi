"""A small genre-neutral game for instance tests: bodies, the Flow and
heatcraft kits, explore, and a few test-only systems."""

from pathlib import Path

from axis_mundial.context import Context
from axis_mundial.events import Event
from axis_mundial.instance import Controller, Instance
from axis_mundial.kits.explore import Explore
from axis_mundial.kits.flow import Flow
from axis_mundial.kits.heatcraft import Heatcraft
from axis_mundial.system import Affordance, Refuse, ResourceSpec, System, action, on

ARENA = Path(__file__).parent / "arena"


class Body(System):
    """hp and stamina, starting items, and a record of interesting events."""

    def resources(self):
        return [
            ResourceSpec("hp", "Health", 50),
            ResourceSpec("stamina", "Stamina", 30, regen=1.0),
        ]

    def setup(self) -> None:
        self.seen: list[Event] = []

    @on("entity.created")
    def _kit(self, ctx: Context, ev: Event):
        return [ctx.give(ctx.actor, "bag", "ore", 4), ctx.give(ctx.actor, "bag", "coal", 2)]

    @on("flow.ended", "entity.died", "instance.opened", "instance.closed", "heatcraft.finished")
    def _seen(self, ctx: Context, ev: Event):
        self.seen.append(ev)


class Tally(Instance):
    """Event-driven: count to `goal`, then close and pay one ore per count."""

    commands = ("add",)
    idle_seconds = 60

    def open(self, ctx):
        self.count = 0
        return [ctx.give(m, "bag", "coal", -1) for m in self.members]

    def act(self, seat, command, target, args):
        n = int(args.get("n", 1))
        if n < 1:
            raise Refuse("Count up.")
        self.count += n
        self.emit("added", n=n, by=seat)
        if self.count >= self.params.get("goal", 3):
            self.outcome = "done"

    def view(self, viewer):
        return {"count": self.count}

    def affordances(self, viewer):
        return [Affordance("add", "Add one", args={"n": 1})]

    def close(self, ctx):
        return [ctx.give(m, "bag", "ore", self.count) for m in self.members]

    @classmethod
    def recover(cls, ctx, record):
        return [ctx.give(m, "bag", "coal", 1) for m in record["members"]]


class Clock3(Instance):
    """Ticks once a second; closes after three ticks."""

    tick_seconds = 1.0

    def step(self):
        self.emit("tock")
        if self.ticks >= 2:
            self.outcome = "rang"


class Hum(Instance):
    """Runs alongside idle progress (catch_up) and allows the `hush` action."""

    catch_up = True
    allows = ("say", "whisper", "hush")


class Adder(Controller):
    def decide(self, inst, seat):
        return ("add", None, {"n": 1})


class Games(System):
    """Test-only actions that open instances."""

    instances = {"tally": Tally, "clock3": Clock3, "hum": Hum}

    @action("hum", group="scene")
    def hum(self, ctx: Context):
        return [ctx.open_instance("hum", {"solo": [ctx.actor.id]})]

    @action("hush", affordance=False)
    def hush(self, ctx: Context):
        inst = ctx.instance(ctx.actor)
        if inst is None:
            raise Refuse("Nothing to hush.")
        inst.outcome = "hushed"

    @action("tally", group="scene")
    def tally(self, ctx: Context):
        sides = {"players": [ctx.actor.id] + ([ctx.target] if ctx.target else [])}
        return [ctx.open_instance("tally", sides, goal=3)]

    @action("clock", group="scene")
    def clock(self, ctx: Context):
        return [ctx.open_instance("clock3", {"solo": [ctx.actor.id]})]

    @action("duel", affordance=False)
    def duel(self, ctx: Context):
        return [ctx.open_instance("flow", {"a": [ctx.actor.id], "b": [ctx.target]})]

    @action("spar", affordance=False)
    def spar(self, ctx: Context):
        flow: Flow = self.world.by_name["flow"]  # type: ignore[assignment]
        return [flow.fight(ctx, ctx.actor, ctx.target)]


def arena_systems():
    return [Body(), Explore(), Flow(), Heatcraft(), Games()]
