"""Effects: the only way the world changes.

Resolvers, event handlers and catch-up handlers return lists of effects; the
world applies them inside one unit of work, so an action either happens
completely or not at all. Each effect may emit events, which other systems
react to with more effects in the same unit of work.

A game adds its own effects by subclassing `Effect` and implementing
`apply`. Keep custom effects small and composed from the built-ins where you
can, so events keep flowing.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .entity import Entity, Location
from .events import Event
from .schema import Component

if TYPE_CHECKING:
    from .world import UnitOfWork


class EffectError(Exception):
    """An effect could not apply (not enough items, unknown location...).

    The whole action is rolled back and the message (a text key or a plain
    sentence) is shown to the player.
    """

    def __init__(self, key: str, **values: Any):
        super().__init__(key)
        self.key = key
        self.values = values


class Effect:
    """Base class. `apply` mutates the unit of work's copies and returns events."""

    def apply(self, uow: UnitOfWork) -> list[Event]:
        raise NotImplementedError


@dataclass
class Modify(Effect):
    """Change fields of an entity's component, creating it (defaults) if missing."""

    entity: str
    component: type[Component]
    changes: dict[str, Any]

    def apply(self, uow: UnitOfWork) -> list[Event]:
        e = uow.entity(self.entity)
        c = e.get(self.component)
        data = (c.model_dump() if c else {}) | self.changes
        e.components[self.component.key] = self.component.model_validate(data)
        return [Event("component.changed", e.id, {"component": self.component.key})]


@dataclass
class Attach(Effect):
    """Set (or replace) a whole component on an entity."""

    entity: str
    component: Component

    def apply(self, uow: UnitOfWork) -> list[Event]:
        e = uow.entity(self.entity)
        e.components[type(self.component).key] = self.component
        return [Event("component.changed", e.id, {"component": type(self.component).key})]


@dataclass
class Detach(Effect):
    """Remove a component from an entity (no-op if absent)."""

    entity: str
    component: type[Component]

    def apply(self, uow: UnitOfWork) -> list[Event]:
        e = uow.entity(self.entity)
        if e.components.pop(self.component.key, None) is None:
            return []
        return [Event("component.changed", e.id, {"component": self.component.key})]


@dataclass
class ChangeResource(Effect):
    """Add `delta` to a resource (or `set` it), clamped to 0..max."""

    entity: str
    name: str
    delta: float = 0.0
    set: float | None = None

    def apply(self, uow: UnitOfWork) -> list[Event]:
        e = uow.entity(self.entity)
        before = e.resources.get(self.name, 0.0)
        value = self.set if self.set is not None else before + self.delta
        top = uow.world.resource_max(e, self.name)
        e.resources[self.name] = max(0.0, min(top, value))
        change = e.resources[self.name] - before
        if not change:
            return []
        return [Event("resource.changed", e.id, {"resource": self.name, "change": change})]


@dataclass
class Move(Effect):
    """Put an entity in another location."""

    entity: str
    to: str

    def apply(self, uow: UnitOfWork) -> list[Event]:
        if not uow.has_location(self.to):
            raise EffectError("Unknown location {to}.", to=self.to)
        e = uow.entity(self.entity)
        before, e.location = e.location, self.to
        if before == self.to:
            return []
        return [Event("entity.moved", e.id, {"from": before, "to": self.to}, location=self.to)]


@dataclass
class Give(Effect):
    """Add `qty` of an item to one of an entity's containers (negative removes)."""

    entity: str
    container: str
    item: str
    qty: int

    def apply(self, uow: UnitOfWork) -> list[Event]:
        if self.item not in uow.world.content.defs.get("items", {}):
            raise EffectError("Unknown item {item}.", item=self.item)
        e = uow.entity(self.entity)
        bag = e.containers.setdefault(self.container, {})
        have = bag.get(self.item, 0)
        if have + self.qty < 0:
            raise EffectError("items.not_enough", item=uow.world.item_name(self.item))
        bag[self.item] = have + self.qty
        if not bag[self.item]:
            del bag[self.item]
        if not self.qty:
            return []
        data = {"container": self.container, "item": self.item, "qty": self.qty}
        return [Event("items.changed", e.id, data)]


@dataclass
class Take(Effect):
    """Remove `qty` of an item, spending from `containers` in order (default: all)."""

    entity: str
    item: str
    qty: int
    containers: tuple[str, ...] | None = None

    def apply(self, uow: UnitOfWork) -> list[Event]:
        e = uow.entity(self.entity)
        order = self.containers if self.containers is not None else tuple(e.containers)
        if e.count(self.item, order) < self.qty:
            raise EffectError("items.not_enough", item=uow.world.item_name(self.item))
        left, events = self.qty, []
        for c in order:
            n = min(left, e.containers.get(c, {}).get(self.item, 0))
            if n:
                events += Give(e.id, c, self.item, -n).apply(uow)
                left -= n
        return events


@dataclass
class Transfer(Effect):
    """Move items between containers (of one entity or two). `items=None` moves all."""

    source: str
    source_container: str
    dest: str
    dest_container: str
    items: dict[str, int] | None = None

    def apply(self, uow: UnitOfWork) -> list[Event]:
        src = uow.entity(self.source)
        items = dict(
            src.containers.get(self.source_container, {}) if self.items is None else self.items
        )
        events: list[Event] = []
        for item, qty in items.items():
            events += Give(self.source, self.source_container, item, -qty).apply(uow)
            events += Give(self.dest, self.dest_container, item, qty).apply(uow)
        return events


@dataclass
class Spawn(Effect):
    """Add a new entity to the world."""

    entity: Entity

    def apply(self, uow: UnitOfWork) -> list[Event]:
        if not uow.has_location(self.entity.location):
            raise EffectError("Unknown location {to}.", to=self.entity.location)
        self.entity.last_tick = self.entity.last_tick or uow.now
        uow.world.init_resources(self.entity)
        uow.add(self.entity)
        return [Event("entity.spawned", self.entity.id, {}, location=self.entity.location)]


@dataclass
class Despawn(Effect):
    """Remove an entity from the world (and from storage)."""

    entity: str

    def apply(self, uow: UnitOfWork) -> list[Event]:
        e = uow.entity(self.entity)
        uow.remove(e.id)
        data = {"kind": e.kind, "name": e.name}
        return [Event("entity.despawned", e.id, data, location=e.location)]


@dataclass
class Emit(Effect):
    """Emit a game event for other systems (and data triggers) to react to."""

    name: str
    data: dict[str, Any] = field(default_factory=dict)
    actor: str | None = None
    location: str | None = None

    def apply(self, uow: UnitOfWork) -> list[Event]:
        return [Event(self.name, self.actor, dict(self.data), location=self.location)]


@dataclass
class Journal(Effect):
    """Add a line to an entity's journal, from a text key (or plain sentence)."""

    entity: str
    key: str
    values: dict[str, Any] = field(default_factory=dict)

    def apply(self, uow: UnitOfWork) -> list[Event]:
        e = uow.entity(self.entity)
        e.journal.append(uow.world.text(self.key, **self.values))
        e.journal_count += 1
        del e.journal[: -uow.world.journal_size]
        return []


@dataclass
class Message(Effect):
    """Send a transient message (chat, a notice) after the action commits.

    Delivered to the entity ids in `to`, or to everyone online in `location`.
    Nothing is stored except a location's recent chat lines.
    """

    payload: dict[str, Any]
    to: tuple[str, ...] = ()
    location: str | None = None
    keep: bool = False  # keep in the location's chat history
    exclude: tuple[str, ...] = ()  # ids that don't get it (e.g. the one arriving)

    def apply(self, uow: UnitOfWork) -> list[Event]:
        uow.messages.append(self)
        return []


@dataclass
class Schedule(Effect):
    """Emit an event later: `delay` seconds from now. Survives restarts."""

    delay: float
    name: str
    data: dict[str, Any] = field(default_factory=dict)
    actor: str | None = None

    def apply(self, uow: UnitOfWork) -> list[Event]:
        uow.schedule(uow.now + self.delay, self.name, self.data, self.actor)
        return []


@dataclass
class SetState(Effect):
    """Set (or replace) a state component on a location."""

    location: str
    component: Component

    def apply(self, uow: UnitOfWork) -> list[Event]:
        loc = uow.location(self.location)
        loc.state[type(self.component).key] = self.component
        key = type(self.component).key
        return [Event("location.changed", None, {"component": key}, location=self.location)]


@dataclass
class OpenLocation(Effect):
    """Create a location at runtime from a template location (`template = true`
    in its definition), for a dungeon run, a player's room or a camp.

    Build it with `ctx.open_location(...)`, which picks the id up front so you
    can move entities into it in the same list of effects.

    Attributes:
        template: the template location's id.
        id: the new location's id.
        name: display name (default: the template's).
        exits: exits (default: the template's).
        ephemeral: remove it when no player is online in it (after
            `[settings.world] place_grace` seconds).
        return_to: where entities go when it is removed (default: the start).
    """

    template: str
    id: str = ""
    name: str | None = None
    exits: list[str] | None = None
    ephemeral: bool = True
    return_to: str | None = None

    def apply(self, uow: UnitOfWork) -> list[Event]:
        world = uow.world
        base = world.locations.get(self.template)
        if base is None or not getattr(base.definition, "template", False):
            raise EffectError("Unknown location template {template}.", template=self.template)
        lid = self.id or f"{self.template}~{uuid.uuid4().hex[:8]}"
        if uow.has_location(lid):
            raise EffectError("Location {id} already exists.", id=lid)
        for x in [*(self.exits or ()), *([self.return_to] if self.return_to else [])]:
            if not uow.has_location(x):
                raise EffectError("Unknown location {to}.", to=x)
        place = {
            "template": self.template,
            "name": self.name,
            "exits": list(self.exits) if self.exits is not None else None,
            "ephemeral": self.ephemeral,
            "return_to": self.return_to,
            "created": uow.now,
        }
        uow.state("places")[lid] = place
        uow.dropped.discard(lid)
        uow.locations[lid] = Location(world.place_definition(base.definition, lid, place))
        uow.places.add(lid)
        return [Event("location.created", None, {"template": self.template}, location=lid)]


@dataclass
class CloseLocation(Effect):
    """Remove a runtime location. Players in it (online or not) move to its
    `return_to` location; NPCs in it are despawned."""

    location: str

    def apply(self, uow: UnitOfWork) -> list[Event]:
        world = uow.world
        places = uow.state("places")
        place = places.get(self.location)
        if place is None or self.location in uow.dropped:
            raise EffectError("{location} is not a runtime location.", location=self.location)
        to = place.get("return_to") or world.settings.start
        ids = set(world.occupants(self.location))
        ids |= {i for i, e in uow.entities.items() if e.location == self.location}
        events: list[Event] = []
        for i in sorted(ids - uow.removed):
            e = uow.entity(i)
            if e.location != self.location:
                continue
            if e.is_player:
                events += Move(i, to).apply(uow)
            else:
                events += Despawn(i).apply(uow)
        del places[self.location]
        uow.locations.pop(self.location, None)
        uow.dropped.add(self.location)
        data = {"template": place.get("template")}
        events.append(Event("location.removed", None, data, location=self.location))
        return events
