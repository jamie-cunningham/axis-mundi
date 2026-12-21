"""Triggers: when / if / then rules in data, for quests and world reactions.

A trigger listens for one event, checks conditions about the event's actor,
and applies a list of small effects to that actor. The grammar is fixed and
small on purpose: anything more involved is a system with an `@on` handler.

    [triggers.wolf_bounty]
    on = "instance.closed"
    if = [{ data = { outcome = "won" } }, { flag = "bounty_taken" }]
    then = [
      { counter = "wolves", add = 1 },
      { journal = "bounty.progress" },
    ]

    [triggers.bounty_done]
    on = "mark.changed"
    if = [{ counter = "wolves", at_least = 5 }]
    then = [{ give = "coin", qty = 20 }, { unflag = "bounty_taken" }]
    once = true

Conditions (`if`, all must hold; one table may combine several):

| key | holds when |
|---|---|
| `data = {k = v}` | the event's data has these values |
| `location = "id"` | the actor stands there |
| `tags = {k = v}` | the actor's location has these tags (`true` = present) |
| `kind = "npc"` | the actor is of this entity kind |
| `has = {item = n}` | the actor holds at least these items |
| `flag = "x"` / `not_flag = "x"` | the actor has / lacks this flag |
| `counter = "x"` with `at_least` / `below` | the actor's counter compares so |
| `resource = "hp"` with `at_least` / `below` | the actor's pool compares so |
| `chance = 0.3` | a roll succeeds |

Actions (`then`, in order; exactly one verb per table):

| key | does |
|---|---|
| `give = "item"`, `qty`, `container` | gives items (container default: the first in `[settings.world] containers`) |
| `take = "item"`, `qty` | takes items from any container |
| `journal = "text key"` / `notice = "text key"` | a journal line / a one-off feed line |
| `emit = "event"`, `data` | emits a game event |
| `flag = "x"` / `unflag = "x"` | sets / clears a flag |
| `counter = "x"`, `add` or `set` | changes a counter |
| `move = "location"` | moves the actor |
| `resource = "hp"`, `delta` | changes a pool |
| `schedule = "event"`, `delay`, `data` | emits an event later |

Texts get the event's data and the actor's `name` as values. `once = true`
fires a trigger at most once per actor. Flags and counters live in the
actor's `Marks` component; games read them with `entity.get(Marks)` and
change them with the `SetMark` effect, which emits `mark.changed`
(data: `mark`, `value`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import effects as fx
from .events import Event
from .schema import Component, Definition, Ref
from .system import System

if TYPE_CHECKING:
    from .context import Context
    from .entity import Entity
    from .world import UnitOfWork


class Marks(Component):
    """Flags and counters on an entity, for triggers and quests."""

    flags: list[str] = Field(default_factory=list)
    counters: dict[str, float] = Field(default_factory=dict)


@dataclass
class SetMark(fx.Effect):
    """Set or clear a flag, or change a counter, on an entity's `Marks`."""

    entity: str
    flag: str | None = None
    unflag: str | None = None
    counter: str | None = None
    add: float = 0.0
    set: float | None = None

    def apply(self, uow: UnitOfWork) -> list[Event]:
        e = uow.entity(self.entity)
        m = e.get(Marks) or Marks()
        flags, counters = list(m.flags), dict(m.counters)
        if self.flag and self.flag not in flags:
            flags.append(self.flag)
            mark, value = self.flag, 1.0
        elif self.unflag and self.unflag in flags:
            flags.remove(self.unflag)
            mark, value = self.unflag, 0.0
        elif self.counter:
            value = self.set if self.set is not None else counters.get(self.counter, 0.0) + self.add
            counters[self.counter] = value
            mark = self.counter
        else:
            return []
        e.components[Marks.key] = Marks(flags=flags, counters=counters)
        return [
            Event("component.changed", e.id, {"component": Marks.key}),
            Event("mark.changed", e.id, {"mark": mark, "value": value}),
        ]


class When(BaseModel):
    """One condition table (see the module docs)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    data: dict[str, Any] | None = None
    location: Ref("locations") | None = None
    tags: dict[str, Any] | None = None
    kind: str | None = None
    has: dict[Ref("items"), int] | None = None
    flag: str | None = None
    not_flag: str | None = None
    counter: str | None = None
    resource: str | None = None
    at_least: float | None = None
    below: float | None = None
    chance: float | None = None

    @model_validator(mode="after")
    def _compare(self) -> When:
        compares = self.at_least is not None or self.below is not None
        if self.counter and self.resource:
            raise ValueError("use counter or resource, not both")
        if compares and not (self.counter or self.resource):
            raise ValueError("at_least / below need a counter or a resource")
        return self


VERBS = (
    "give",
    "take",
    "journal",
    "notice",
    "emit",
    "flag",
    "unflag",
    "counter",
    "move",
    "resource",
    "schedule",
)


class Do(BaseModel):
    """One action table (see the module docs)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    give: Ref("items") | None = None
    take: Ref("items") | None = None
    qty: int = 1
    container: str | None = None
    journal: str | None = None
    notice: str | None = None
    emit: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    flag: str | None = None
    unflag: str | None = None
    counter: str | None = None
    add: float = 1.0
    set: float | None = None
    move: Ref("locations") | None = None
    resource: str | None = None
    delta: float = 0.0
    schedule: str | None = None
    delay: float = 0.0

    @model_validator(mode="after")
    def _one_verb(self) -> Do:
        verbs = [v for v in VERBS if getattr(self, v) is not None]
        if len(verbs) != 1:
            raise ValueError(f"each action needs exactly one of {', '.join(VERBS)}")
        return self

    @property
    def verb(self) -> str:
        return next(v for v in VERBS if getattr(self, v) is not None)


class TriggerDef(Definition):
    """A when / if / then rule, from `[triggers.<id>]`."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    on: str
    if_: list[When] = Field(default_factory=list, alias="if")
    then: list[Do] = Field(min_length=1)
    once: bool = False


class Triggers(System):
    """Runs the data's triggers (see the module docs)."""

    name = "triggers"
    components = (Marks,)
    definitions = {"triggers": TriggerDef}

    def setup(self) -> None:
        self._by_event: dict[str, list[TriggerDef]] = {}
        for t in self.world.content.all("triggers").values():
            self._by_event.setdefault(t.on, []).append(t)
        for name in self._by_event:
            self.world.handlers[name].append(self._fire)

    def _holds(self, ctx: Context, e: Entity, ev: Event, w: When) -> bool:
        if w.data is not None and any(ev.data.get(k) != v for k, v in w.data.items()):
            return False
        if w.location is not None and e.location != w.location:
            return False
        if w.tags is not None:
            tags = ctx.loc(e.location).tags
            for k, want in w.tags.items():
                have = tags.get(k)
                if (want is True and not have) or (want is not True and have != want):
                    return False
        if w.kind is not None and e.kind != w.kind:
            return False
        if w.has is not None and any(e.count(i) < q for i, q in w.has.items()):
            return False
        marks = e.get(Marks) or Marks()
        if w.flag is not None and w.flag not in marks.flags:
            return False
        if w.not_flag is not None and w.not_flag in marks.flags:
            return False
        value = None
        if w.counter is not None:
            value = marks.counters.get(w.counter, 0.0)
        elif w.resource is not None:
            value = e.resources.get(w.resource, 0.0)
        if value is not None:
            if w.at_least is not None and value < w.at_least:
                return False
            if w.below is not None and value >= w.below:
                return False
        return w.chance is None or ctx.rng.random() < w.chance

    def _effect(self, ctx: Context, e: Entity, d: Do, values: dict) -> fx.Effect:
        v = d.verb
        if v == "give":
            container = d.container or (self.world.settings.containers or ["bag"])[0]
            return ctx.give(e, container, d.give, d.qty)
        if v == "take":
            return ctx.take(e, d.take, d.qty)
        if v == "journal":
            return ctx.journal(e, d.journal, **values)
        if v == "notice":
            return ctx.notice(e, d.notice, **values)
        if v == "emit":
            return fx.Emit(d.emit, dict(d.data), e.id, e.location)
        if v in ("flag", "unflag"):
            return SetMark(e.id, flag=d.flag, unflag=d.unflag)
        if v == "counter":
            return SetMark(e.id, counter=d.counter, add=d.add, set=d.set)
        if v == "move":
            return ctx.move(e, d.move)
        if v == "resource":
            return ctx.resource(e, d.resource, d.delta)
        return fx.Schedule(d.delay, d.schedule, dict(d.data), e.id)

    def _fire(self, ctx: Context, ev: Event):
        e = ctx.actor
        if e is None:
            return None
        out: list[fx.Effect] = []
        for t in self._by_event.get(ev.name, ()):
            marks = e.get(Marks) or Marks()
            seen = f"trigger:{t.id}"
            if t.once and seen in marks.flags:
                continue
            if not all(self._holds(ctx, e, ev, w) for w in t.if_):
                continue
            values = {k: v for k, v in ev.data.items() if isinstance(k, str)} | {"name": e.name}
            if t.once:
                out.append(SetMark(e.id, flag=seen))
            out += [self._effect(ctx, e, d, values) for d in t.then]
        return out
