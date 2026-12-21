"""NPCs: entities without a login, moved by controllers on the world clock.

An NPC is an ordinary entity: it stands somewhere, holds items, has
resources and components, joins groups and fights in instances. What makes
it act is a `Mind` component naming a controller a system registered
(`System.controllers = {"wander": Wander}`). About every `Mind.every`
seconds the world asks that controller's `think(ctx, npc)` for an action and
submits it through the same pipeline a player's tap goes through, so every
check, cost, guard and event applies to NPCs too.

Curated NPCs come from data and exist from the first boot:

    [npcs.ferryman]
    name = "Old Ferryman"
    kind = "npc"            # entity kind (default "npc")
    location = "dock"
    controller = "wander"   # a registered controller ("" = never acts)
    every = 8.0             # seconds between thoughts
    args = { radius = 1 }   # keyword arguments for the controller
    respawn = 300           # seconds after it is despawned (omit = never)

Its entity id is `npc-<id>`, so systems and triggers can name it. A game
spawns other NPCs at runtime with `ctx.spawn(..., components=[Mind(...)])`.
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from . import effects as fx
from .context import Context
from .entity import Entity
from .events import Event
from .schema import Component, Definition, Ref
from .system import System, on


class Mind(Component):
    """Makes an NPC act on the world clock.

    Attributes:
        controller: a controller name some system registered.
        every: seconds between thoughts (0 = never think).
        args: keyword arguments the controller is built with.
        source: the `npcs` definition the NPC came from, if any.
    """

    controller: str = ""
    every: float = 5.0
    args: dict[str, Any] = Field(default_factory=dict)
    source: str = ""


class NpcDef(Definition):
    """A curated NPC, from `[npcs.<id>]` (see the module docs)."""

    name: str
    kind: str = "npc"
    location: Ref("locations")
    controller: str = ""
    every: float = 5.0
    args: dict[str, Any] = Field(default_factory=dict)
    respawn: float | None = None


def npc_id(definition_id: str) -> str:
    """The entity id of the NPC made from `[npcs.<definition_id>]`."""
    return f"npc-{definition_id}"


class Npcs(System):
    """Spawns the curated NPCs from data and respawns them after a despawn."""

    name = "npcs"
    components = (Mind,)
    definitions = {"npcs": NpcDef}

    def make(self, d: NpcDef) -> Entity:
        """A fresh entity for an NPC definition."""
        mind = Mind(controller=d.controller, every=d.every, args=dict(d.args), source=d.id)
        return Entity(
            id=npc_id(d.id),
            kind=d.kind,
            name=d.name,
            location=d.location,
            components={Mind.key: mind},
        )

    def setup(self) -> None:
        bad = [
            f"npcs.{d.id}: no system registers controller {d.controller!r}"
            for d in self.world.content.all("npcs").values()
            if d.controller and d.controller not in self.world.controller_types
        ]
        if bad:
            raise ValueError("Bad game data:\n  " + "\n  ".join(bad))
        waiting = {j["data"].get("npc") for j in self.world.jobs if j.get("name") == "npc.respawn"}
        for d in self.world.content.all("npcs").values():
            if d.id in waiting or self.world.exists(npc_id(d.id)):
                continue
            self.world.add_entity(self.make(d))

    @on("entity.despawned")
    def _despawned(self, ctx: Context, ev: Event):
        if not ev.actor or not ev.actor.startswith("npc-"):
            return None
        d = self.world.content.all("npcs").get(ev.actor[4:])
        if d is None or d.respawn is None:
            return None
        return [fx.Schedule(d.respawn, "npc.respawn", {"npc": d.id})]

    @on("npc.respawn")
    def _respawn(self, ctx: Context, ev: Event):
        d = self.world.content.all("npcs").get(ev.data.get("npc", ""))
        if d is None or self.world.exists(npc_id(d.id)):
            return None
        return [fx.Spawn(self.make(d))]
