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

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .entity import Entity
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
        if self.to not in uow.world.locations:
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
        uow.add(self.entity)
        return [Event("entity.spawned", self.entity.id, {}, location=self.entity.location)]


@dataclass
class Despawn(Effect):
    """Remove an entity from the world (and from storage)."""

    entity: str

    def apply(self, uow: UnitOfWork) -> list[Event]:
        e = uow.entity(self.entity)
        uow.remove(e.id)
        return [Event("entity.despawned", e.id, {}, location=e.location)]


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
