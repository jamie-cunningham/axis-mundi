"""The axis-mundial quickstart: a whole (tiny) game in one file.

Run it from the repository's server/ folder:

    uv run uvicorn --app-dir ../examples/quickstart game:app --reload

then open http://127.0.0.1:8000/docs to try the API.
"""

from __future__ import annotations

import os
from pathlib import Path

from axis_mundial.app import create_app
from axis_mundial.context import Context
from axis_mundial.events import Event
from axis_mundial.kits.explore import Explore
from axis_mundial.kits.haul import Haul
from axis_mundial.kits.loot import Loot, LootKit
from axis_mundial.schema import Component
from axis_mundial.store import SqliteStore
from axis_mundial.system import Requires, ResourceSpec, System, action, on
from axis_mundial.world import World

DATA = Path(__file__).parent / "data"


# 1. Your data on a character: a component.
class Experience(Component):
    level: int = 1
    xp: int = 0


# 2. Your rules: a system.
class Training(System):
    components = (Experience,)
    texts = {"train.level": "You reach level {level}!"}

    def _level(self, e) -> int:
        x = e.get(Experience)
        return x.level if x else 1

    def resources(self):
        """Your pools. Core clamps them, regenerates them and shows them."""
        return [
            ResourceSpec("hp", "Health", lambda e: 50 + 10 * self._level(e)),
            ResourceSpec("stamina", "Stamina", 30, regen=1 / 60),  # 1 point a minute
        ]

    @on("entity.created")
    def _welcome(self, ctx: Context, ev: Event):
        me = ctx.actor
        return [
            ctx.attach(me, Experience()),
            ctx.give(me, "bag", "bandage", 2),
            ctx.journal(me, "{name} steps into the village.", name=me.name),
        ]

    @action(
        "train", group="scene", requires=Requires(tags={"training": True}, costs={"stamina": 5})
    )
    def train(self, ctx: Context):
        me, x = ctx.actor, ctx.actor.require(Experience)
        xp, level = x.xp + 5, x.level
        out = []
        if xp >= 10 * level:
            xp, level = 0, level + 1
            out.append(ctx.journal(me, "train.level", level=level))
        return [ctx.modify(me, Experience, xp=xp, level=level), *out]

    @on("encounter")  # emitted by the explore kit's tables
    def _fight(self, ctx: Context, ev: Event):
        me = ctx.actor
        if me.resources["hp"] > 20:
            return [ctx.resource(me, "hp", -20), Loot(me.id, ev.data["enemy"], container="haul")]
        return [
            ctx.emit("entity.died"),
            ctx.move(me, "village"),
            ctx.resource(me, "hp", set=10),
            ctx.journal(me, "You fall, and wake in the village."),
        ]

    def view(self, ctx: Context):
        x = ctx.actor.get(Experience) or Experience()
        return {"level": x.level, "xp": x.xp, "xp_to_level": 10 * x.level}


# 3. Your world: your systems plus the kits you want.
def make_world() -> World:
    store = SqliteStore(os.environ.get("QUICKSTART_DB", "quickstart.db"))
    return World([Explore(), LootKit(), Haul(), Training()], DATA, store=store)


app = create_app(make_world, title="Quickstart")
