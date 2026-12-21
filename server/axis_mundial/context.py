"""The context handed to resolvers, checks, handlers and views.

It reads the world (as the current unit of work sees it) and builds effects.
Building an effect changes nothing: return the effects and the world applies
them. Entity arguments accept an `Entity` or its id.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, Any

from . import effects as fx
from . import groups as grp
from . import ledger as led
from .entity import Entity, Location
from .instance import Controller, Instance, OpenInstance
from .schema import Component

if TYPE_CHECKING:
    from .content import Content
    from .world import UnitOfWork, World


def _id(e: Entity | str) -> str:
    return e if isinstance(e, str) else e.id


class Context:
    """What a system sees while it works. See the module docs."""

    def __init__(
        self,
        world: World,
        uow: UnitOfWork | None,
        actor: Entity | None = None,
        *,
        action: str | None = None,
        target: str | None = None,
        args: Any = None,
    ):
        self.world = world
        self.uow = uow
        self.actor = actor
        self.action = action
        self.target = target
        self.args = args

    # ----- reading -----------------------------------------------------------
    @property
    def now(self) -> float:
        return self.uow.now if self.uow else self.world.clock()

    @property
    def rng(self) -> random.Random:
        return self.world.rng

    @property
    def content(self) -> Content:
        return self.world.content

    @property
    def location(self) -> Location:
        """The actor's location."""
        if self.actor is None:
            raise RuntimeError("no actor in this context")
        return self.loc(self.actor.location)

    def loc(self, location_id: str) -> Location:
        """A location, as this unit of work sees it."""
        if self.uow:
            return self.uow.location(location_id)
        return self.world.locations[location_id]

    def entity(self, e: Entity | str) -> Entity:
        """An entity, as this unit of work sees it."""
        if self.uow:
            return self.uow.entity(_id(e))
        return self.world.get(_id(e))

    def here(self, location_id: str | None = None) -> list[Entity]:
        """Entities present in a location (default: the actor's): online
        players and every NPC. The actor is included."""
        where = location_id or (self.actor.location if self.actor else "")
        return [self.entity(i) for i in self.world.present(where)]

    def instance(self, e: Entity | str) -> Instance | None:
        """The open instance an entity is in, if any."""
        return self.world.instance_of(_id(e))

    def max(self, e: Entity | str, resource: str) -> float:
        """A resource's current maximum for an entity."""
        return self.world.resource_max(self.entity(e), resource)

    def text(self, key: str, **values: Any) -> str:
        """Render a text template (or return a plain sentence unchanged)."""
        return self.world.text(key, **values)

    def state(self, key: str) -> Any:
        """World-level state `key` as this unit of work sees it (read it; change
        it only from an effect, through `uow.state`)."""
        return self.uow.state(key) if self.uow else self.world.kv.get(key, {})

    def groups(self, e: Entity | str, type: str | None = None) -> list[grp.Group]:
        """The groups an entity belongs to (optionally of one type)."""
        return grp.groups_of(self.state("groups"), _id(e), type)

    def group(self, group_id: str) -> grp.Group | None:
        """A group by id, or None."""
        raw = self.state("groups").get(group_id)
        return grp.Group.load(raw) if raw is not None else None

    def held(self, ledger: str, holder: Entity | str) -> float:
        """How much of a ledger a holder has."""
        return led.holdings(self.state("ledgers"), ledger).get(_id(holder), 0.0)

    def free(self, ledger: str) -> float:
        """What is left in a ledger's pool."""
        return led.free(self.world, self.state("ledgers"), ledger)

    def reply(self, **data: Any) -> None:
        """Extra data returned to the client that submitted the action."""
        if self.uow:
            self.uow.reply.update(data)

    # ----- building effects ---------------------------------------------------
    def modify(self, e: Entity | str, component: type[Component], **changes: Any) -> fx.Modify:
        return fx.Modify(_id(e), component, changes)

    def attach(self, e: Entity | str, component: Component) -> fx.Attach:
        return fx.Attach(_id(e), component)

    def detach(self, e: Entity | str, component: type[Component]) -> fx.Detach:
        return fx.Detach(_id(e), component)

    def resource(
        self, e: Entity | str, name: str, delta: float = 0.0, *, set: float | None = None
    ) -> fx.ChangeResource:
        return fx.ChangeResource(_id(e), name, delta, set)

    def move(self, e: Entity | str, to: str) -> fx.Move:
        return fx.Move(_id(e), to)

    def give(self, e: Entity | str, container: str, item: str, qty: int = 1) -> fx.Give:
        return fx.Give(_id(e), container, item, qty)

    def take(
        self, e: Entity | str, item: str, qty: int = 1, containers: tuple[str, ...] | None = None
    ) -> fx.Take:
        return fx.Take(_id(e), item, qty, containers)

    def transfer(
        self,
        source: Entity | str,
        source_container: str,
        dest: Entity | str,
        dest_container: str,
        items: dict[str, int] | None = None,
    ) -> fx.Transfer:
        return fx.Transfer(_id(source), source_container, _id(dest), dest_container, items)

    def emit(self, name: str, *, actor: Entity | str | None = None, **data: Any) -> fx.Emit:
        a = _id(actor) if actor is not None else (self.actor.id if self.actor else None)
        where = self.entity(a).location if a else None
        return fx.Emit(name, data, a, where)

    def journal(self, e: Entity | str, key: str, **values: Any) -> fx.Journal:
        return fx.Journal(_id(e), key, values)

    def notice(self, e: Entity | str, key: str, **values: Any) -> fx.Message:
        """A one-off line for one player's feed (not stored)."""
        text = self.text(key, **values)
        return fx.Message({"type": "message", "kind": "notice", "text": text}, to=(_id(e),))

    def schedule(self, delay: float, name: str, **data: Any) -> fx.Schedule:
        return fx.Schedule(delay, name, data, self.actor.id if self.actor else None)

    def set_state(self, location_id: str, component: Component) -> fx.SetState:
        return fx.SetState(location_id, component)

    def spawn(
        self,
        kind: str,
        name: str,
        location: str,
        components: list[Component] | tuple[Component, ...] = (),
    ) -> fx.Spawn:
        """A new NPC. The effect's `entity.id` is known before it applies."""
        e = Entity.new(kind, name, location=location)
        e.components = {type(c).key: c for c in components}
        return fx.Spawn(e)

    def despawn(self, e: Entity | str) -> fx.Despawn:
        return fx.Despawn(_id(e))

    def open_location(
        self,
        template: str,
        *,
        name: str | None = None,
        exits: list[str] | None = None,
        ephemeral: bool = True,
        return_to: str | None = None,
    ) -> fx.OpenLocation:
        """A runtime location made from `template` (see `OpenLocation`). Its
        `id` is chosen now, so `[loc, ctx.move(actor, loc.id)]` works."""
        lid = f"{template}~{self.rng.getrandbits(40):010x}"
        return fx.OpenLocation(template, lid, name, exits, ephemeral, return_to)

    def close_location(self, location_id: str) -> fx.CloseLocation:
        return fx.CloseLocation(location_id)

    # ----- groups and ledgers ---------------------------------------------------
    def create_group(
        self, type: str, founder: Entity | str | None = None, *, name: str = ""
    ) -> grp.CreateGroup:
        """A new group. The effect's `id` is known before it applies."""
        gid = f"{type}-{self.rng.getrandbits(40):010x}"
        return grp.CreateGroup(type, name, _id(founder) if founder else None, gid)

    def join_group(self, group_id: str, e: Entity | str, role: str | None = None) -> grp.JoinGroup:
        return grp.JoinGroup(group_id, _id(e), role)

    def leave_group(
        self, group_id: str, e: Entity | str, *, reason: str = "left"
    ) -> grp.LeaveGroup:
        return grp.LeaveGroup(group_id, _id(e), reason)

    def set_role(self, group_id: str, e: Entity | str, role: str) -> grp.SetRole:
        return grp.SetRole(group_id, _id(e), role)

    def disband(self, group_id: str) -> grp.DisbandGroup:
        return grp.DisbandGroup(group_id)

    def set_group_state(self, group_id: str, component: Component) -> grp.SetGroupState:
        return grp.SetGroupState(group_id, component)

    def draw(
        self, ledger: str, holder: Entity | str, amount: float, *, partial: bool = False
    ) -> led.Draw:
        return led.Draw(ledger, _id(holder), amount, partial)

    def release(
        self, ledger: str, holder: Entity | str, amount: float | None = None
    ) -> led.Release:
        return led.Release(ledger, _id(holder), amount)

    def shift(
        self,
        ledger: str,
        source: Entity | str,
        dest: Entity | str,
        amount: float | None = None,
    ) -> led.Shift:
        return led.Shift(ledger, _id(source), _id(dest), amount)

    def open_instance(
        self,
        type: str,
        sides: dict[str, list[str]],
        *,
        controllers: dict[str, Controller] | None = None,
        **params: Any,
    ) -> OpenInstance:
        """Open an instance (see `axis_mundial.instance`)."""
        return OpenInstance(type, sides, params, controllers)
