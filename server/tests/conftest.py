"""A small genre-neutral test game built only on the public API.

Vitals    hp (max from Level) and stamina (regenerates); rest; use items;
          starting potion; a level component
Brawls    the explore kit's "encounter" event: take a hit, then loot or die
Town      a `pace` NPC controller, and the shop kit (0.5 features)
"""

from pathlib import Path

import pytest

from axis_mundial.context import Context
from axis_mundial.events import Event
from axis_mundial.instance import Controller
from axis_mundial.kits.explore import Explore
from axis_mundial.kits.haul import Haul
from axis_mundial.kits.loot import Loot, LootKit
from axis_mundial.kits.shop import Shop
from axis_mundial.schema import Component
from axis_mundial.system import Affordance, Refuse, Requires, ResourceSpec, System, action, on
from axis_mundial.testing import FakeClock, Player, make_world

DATA = Path(__file__).parent / "data"


class Level(Component):
    level: int = 1


class Vitals(System):
    components = (Level,)
    texts = {"vitals.rested": "You rest a while.", "vitals.used": "You use a {item}."}

    def _max_hp(self, e) -> float:
        lvl = e.get(Level)
        return 50 + 10 * (lvl.level if lvl else 1)

    def resources(self):
        return [
            ResourceSpec("hp", "Health", self._max_hp),
            ResourceSpec("stamina", "Stamina", 30, regen=0.5, kinds=("character",)),
        ]

    @on("entity.created")
    def _start(self, ctx: Context, ev: Event):
        return [
            ctx.attach(ctx.actor, Level()),
            ctx.give(ctx.actor, "bag", "potion", 1),
            ctx.journal(ctx.actor, "{name} arrives in the square.", name=ctx.actor.name),
        ]

    @action("rest", group="scene", requires=Requires(tags={"rest": True}, cooldown=30))
    def rest(self, ctx: Context):
        return [
            ctx.resource(ctx.actor, "hp", set=ctx.max(ctx.actor, "hp")),
            ctx.journal(ctx.actor, "vitals.rested"),
        ]

    @action("use", group="bag", affordance=False)
    def use(self, ctx: Context):
        item = ctx.content.all("items").get(ctx.target)
        if item is None or "heal" not in item.tags:
            raise Refuse("You can't use that.")
        return [
            ctx.take(ctx.actor, ctx.target, 1),
            ctx.resource(ctx.actor, "hp", item.tags["heal"]),
            ctx.journal(ctx.actor, "vitals.used", item=item.name),
        ]

    @use.affordances
    def _use_offers(self, ctx: Context):
        items = ctx.content.all("items")
        return [
            Affordance("use", f"Use {items[i].name}", target=i)
            for i in sorted({i for bag in ctx.actor.containers.values() for i in bag})
            if "heal" in items[i].tags
        ]


class Brawls(System):
    depends = ("loot", "haul")
    texts = {"brawl.hit": "The {enemy} bites you for {damage}.", "brawl.died": "You fall."}

    @on("encounter")
    def _encounter(self, ctx: Context, ev: Event):
        me = ctx.actor
        damage = 25
        out = [
            ctx.resource(me, "hp", -damage),
            ctx.journal(me, "brawl.hit", enemy=ev.data["enemy"], damage=damage),
        ]
        if me.resources["hp"] - damage <= 0:
            out += [
                ctx.emit("entity.died"),
                ctx.move(me, "square"),
                ctx.resource(me, "hp", set=1),
                ctx.journal(me, "brawl.died"),
            ]
        else:
            out.append(Loot(me.id, ev.data["enemy"], container="haul"))
        return out


class Pace(Controller):
    """Walks back and forth between places."""

    def __init__(self, between: list[str]):
        self.between = between

    def think(self, ctx, entity):
        here = entity.location
        there = next((x for x in self.between if x != here), None)
        return ("go", there, {}) if there in ctx.loc(here).exits else None


class Town(System):
    controllers = {"pace": Pace}


def systems():
    return [Explore(), LootKit(), Haul(), Shop(), Vitals(), Brawls(), Town()]


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def world(clock):
    return make_world(systems(), DATA, clock=clock, seed=1)


@pytest.fixture
def ada(world):
    return Player.join(world, "Ada")


@pytest.fixture
def bo(world):
    return Player.join(world, "Bo")
