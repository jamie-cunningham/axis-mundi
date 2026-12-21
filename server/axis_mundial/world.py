"""The world: systems, content, entities, and the action pipeline.

Every change goes through `World.submit` (or a handler, catch-up or tick
started by the world), in this order:

    1. authorize    rate limit; the actor exists
    2. catch up     regen and @catch_up handlers for the time since last seen
    3. check        Requires (tags, costs, items, cooldown), @guard, @spec.check
    4. started      `action.started` event; handlers' effects apply first
    5. resolve      the action's resolver returns effects (costs are paid first)
    6. apply        effects apply in order; their events trigger @on handlers
    7. persist      the unit of work commits in one store transaction
    8. present      listeners (the app) push fresh views to affected viewers

If anything refuses or fails, nothing changes. All of this is synchronous:
there is no await inside the pipeline, so actions never interleave.
"""

from __future__ import annotations

import contextlib
import copy
import itertools
import json
import logging
import math
import random
import time
from collections import defaultdict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from . import effects as fx
from .content import Content, load_content
from .context import Context
from .core import CORE_SYSTEMS, Cooldowns
from .entity import Entity, Location
from .events import Event
from .instance import Command, Controller, Instance
from .npc import Mind
from .schema import Component
from .store import SqliteStore, Store
from .system import ActionSpec, Affordance, NotHere, Refuse, ResourceSpec, System

PROTOCOL = 2
MAX_DEPTH = 16
log = logging.getLogger("axis_mundial")


@dataclass
class Result:
    """What `submit` returns."""

    ok: bool
    error: str | None = None
    reply: dict[str, Any] = field(default_factory=dict)


@dataclass
class Commit:
    """What one unit of work changed, for listeners (the app pushes views)."""

    entities: set[str]
    locations: set[str]
    messages: list[dict]  # {"payload", "to": [ids]}


class UnitOfWork:
    """Copies of everything one action touches. Discarded on failure."""

    def __init__(self, world: World):
        self.world = world
        self.now = world.clock()
        self.entities: dict[str, Entity] = {}
        self.added: set[str] = set()
        self.removed: set[str] = set()
        self.locations: dict[str, Location] = {}
        self.messages: list[fx.Message] = []
        self.reply: dict[str, Any] = {}
        self.jobs: list[dict] | None = None  # copy of world jobs, if touched
        self.places: set[str] = set()  # locations whose occupants changed
        self.opened: list[Instance] = []  # instances opened by this unit of work
        self.records: dict[str, dict] | None = None  # copy of open-instance records
        self.kv: dict[str, Any] = {}  # copies of world-level state, by key
        self.touched: set[str] = set()  # entities whose view changed without a copy
        self.dropped: set[str] = set()  # runtime locations removed

    def entity(self, entity_id: str) -> Entity:
        if entity_id in self.removed:
            raise KeyError(entity_id)
        e = self.entities.get(entity_id)
        if e is None:
            e = copy.deepcopy(self.world.get(entity_id))
            self.entities[entity_id] = e
            self.places.add(e.location)
        return e

    def add(self, e: Entity) -> None:
        self.entities[e.id] = e
        self.added.add(e.id)

    def remove(self, entity_id: str) -> None:
        self.removed.add(entity_id)
        self.entities.pop(entity_id, None)

    def location(self, location_id: str) -> Location:
        if location_id in self.dropped:
            raise KeyError(location_id)
        loc = self.locations.get(location_id)
        if loc is None:
            base = self.world.locations[location_id]
            loc = Location(base.definition, dict(base.state))
            self.locations[location_id] = loc
        return loc

    def has_location(self, location_id: str) -> bool:
        if location_id in self.dropped:
            return False
        return location_id in self.locations or location_id in self.world.locations

    def state(self, key: str) -> Any:
        """This unit of work's copy of world-level state `key` (a JSON-able
        dict: groups, ledgers, trades...). Saved when the unit of work commits."""
        if key not in self.kv:
            self.kv[key] = copy.deepcopy(self.world.kv.get(key, {}))
        return self.kv[key]

    def touch(self, *entity_ids: str) -> None:
        """Mark entities whose view changed (their clients get a fresh view)."""
        self.touched.update(entity_ids)

    def schedule(self, at: float, name: str, data: dict, actor: str | None) -> None:
        if self.jobs is None:
            self.jobs = list(self.world.jobs)
        self.jobs.append({"at": at, "name": name, "data": data, "actor": actor})

    def record_instance(self, inst_id: str, record: dict | None) -> None:
        if self.records is None:
            self.records = dict(self.world._records)
        if record is None:
            self.records.pop(inst_id, None)
        else:
            self.records[inst_id] = record


class World:
    """A running game world. Build one per server process.

    Args:
        systems: the game's systems and kits, in any order (dependencies are
            checked). Core's own systems are added first automatically.
        data_dir: the game's data folder.
        store: persistence (default: an in-memory SQLite store).
        clock: returns the time in seconds (inject a fake one in tests).
        rng: the world's random source (seed it in tests).
    """

    def __init__(
        self,
        systems: Iterable[System],
        data_dir: str | Path,
        *,
        store: Store | None = None,
        clock: Callable[[], float] = time.time,
        rng: random.Random | None = None,
    ):
        self.systems: list[System] = [s() for s in CORE_SYSTEMS] + list(systems)
        self.store: Store = store if store is not None else SqliteStore(":memory:")
        self.clock = clock
        self.rng = rng or random.Random()
        self.by_name: dict[str, System] = {}
        problems: list[str] = []
        for s in self.systems:
            if s.name in self.by_name:
                problems.append(f"two systems are called {s.name!r}")
            self.by_name[s.name] = s
            s.world = self
        for s in self.systems:
            for dep in s.depends:
                if dep not in self.by_name:
                    problems.append(f"system {s.name!r} needs system {dep!r}")
        if problems:
            raise ValueError("Bad systems:\n  " + "\n  ".join(problems))

        self.content: Content = load_content(data_dir, self.systems)
        self.components: dict[str, type[Component]] = {}
        self.actions: dict[str, ActionSpec] = {}
        self.handlers: dict[str, list[Callable]] = defaultdict(list)
        self.guards: dict[str, list[Callable]] = defaultdict(list)
        self.catch_ups: list[Callable] = []
        self.ticks: list[tuple[float, Callable]] = []
        self.resource_specs: dict[str, ResourceSpec] = {}
        self.instance_types: dict[str, tuple[type[Instance], System]] = {}
        self.controller_types: dict[str, type[Controller]] = {}
        self._register()

        cfg = self.content.settings["world"]
        self.settings = cfg
        self.journal_size: int = cfg.journal_size
        self.locations: dict[str, Location] = {
            lid: Location(d) for lid, d in self.content.all("locations").items()
        }
        self.jobs: list[dict] = []
        self.kv: dict[str, Any] = {}
        self.chat: dict[str, deque[dict]] = {}
        self.online: dict[str, int] = {}
        self._cache: dict[str, Entity] = {}
        self._at: dict[str, set[str]] = defaultdict(set)
        self._buckets: dict[str, tuple[float, float]] = {}
        self._last_tick: dict[Callable, float] = {}
        self._listeners: list[Callable[[Commit], None]] = []
        self._ids = itertools.count(1)
        self.instances: dict[str, Instance] = {}
        self._seat: dict[str, str] = {}  # entity id -> instance id
        self._records: dict[str, dict] = {}
        self._minds: dict[str, tuple[tuple, Controller]] = {}  # npc id -> (signature, controller)
        self._next_think: dict[str, float] = {}
        self._load_world()
        for s in self.systems:
            s.setup()
        self._recover_instances()

    # ===== registration ======================================================
    def _register(self) -> None:
        problems = []
        for s in self.systems:
            for c in s.components:
                if c.key in self.components and self.components[c.key] is not c:
                    problems.append(f"component key {c.key!r} is used twice")
                self.components[c.key] = c
            for spec in s._actions:
                if spec.name in self.actions:
                    problems.append(f"action {spec.name!r} is declared twice")
                bound = copy.copy(spec)
                bound.system = s
                self.actions[spec.name] = bound
            for events, attr in s._handlers:
                for ev in events:
                    self.handlers[ev].append(getattr(s, attr))
            for actions, attr in s._guards:
                for a in actions:
                    self.guards[a].append(getattr(s, attr))
            self.catch_ups += [getattr(s, attr) for attr in s._catch_ups]
            self.ticks += [(sec, getattr(s, attr)) for sec, attr in s._every]
            for name, cls in s.instances.items():
                if name in self.instance_types:
                    problems.append(f"instance type {name!r} is declared twice")
                self.instance_types[name] = (cls, s)
            for name, ctl in s.controllers.items():
                if name in self.controller_types:
                    problems.append(f"controller {name!r} is declared twice")
                self.controller_types[name] = ctl
            for r in s.resources():
                if r.name in self.resource_specs:
                    problems.append(f"resource {r.name!r} is declared twice")
                self.resource_specs[r.name] = r
        if problems:
            raise ValueError("Bad systems:\n  " + "\n  ".join(problems))

    def _load_world(self) -> None:
        state = self.store.load_world()
        skip = ("jobs", "instances")
        self.kv = {
            k: v
            for k, v in state.items()
            if v is not None and k not in skip and not k.startswith("location:")
        }
        for lid, place in self.kv.get("places", {}).items():
            base = self.locations.get(place.get("template", ""))
            if base is not None:
                self.locations[lid] = Location(self.place_definition(base.definition, lid, place))
        for key, raw in state.items():
            if key.startswith("location:") and raw is not None:
                lid = key.split(":", 1)[1]
                if lid in self.locations:
                    comps, _ = self._load_components(raw)
                    self.locations[lid].state = comps
        self.jobs = list(state.get("jobs", []))
        self._records = dict(state.get("instances", {}))
        for rec in self.store.npcs():
            self._cache_put(self._from_record(rec))

    @staticmethod
    def place_definition(template: Any, location_id: str, place: dict) -> Any:
        """The definition of a runtime location made from `template`."""
        changes: dict[str, Any] = {"id": location_id}
        if place.get("name"):
            changes["name"] = place["name"]
        if place.get("exits") is not None:
            changes["exits"] = list(place["exits"])
        if not template.art:
            changes["art"] = template.id
        return template.model_copy(update=changes)

    # ===== text ===============================================================
    def text(self, key: str, **values: Any) -> str:
        """Render text template `key` with `values`. Unknown keys are returned
        as-is, so a plain sentence works anywhere a key does."""
        template = self.content.texts.get(key, key)
        try:
            return template.format(**values)
        except (KeyError, IndexError, ValueError):
            return template

    def item_name(self, item: str) -> str:
        d = self.content.all("items").get(item)
        return d.name if d else item

    # ===== entities ============================================================
    def get(self, entity_id: str) -> Entity:
        """The committed entity (loaded from the store if needed)."""
        e = self._cache.get(entity_id)
        if e is None:
            rec = self.store.load(entity_id)
            if rec is None:
                raise KeyError(entity_id)
            e = self._from_record(rec)
            self._cache_put(e)
        return e

    def by_token(self, token: str) -> Entity | None:
        for e in self._cache.values():
            if e.token == token:
                return e
        rec = self.store.by_token(token)
        if rec is None:
            return None
        e = self._from_record(rec)
        self._cache_put(e)
        return e

    def present(self, location_id: str) -> list[str]:
        """Ids in a location: every NPC, and players who are online."""
        ids = [
            i
            for i in self._at.get(location_id, ())
            if not self._cache[i].is_player or i in self.online
        ]
        return sorted(ids, key=lambda i: self._cache[i].name.lower())

    def occupants(self, location_id: str) -> list[str]:
        """Every entity id in a location, including offline players."""
        return sorted(self._at.get(location_id, ()))

    def _cache_put(self, e: Entity) -> None:
        old = self._cache.get(e.id)
        if old is not None:
            self._at[old.location].discard(e.id)
        self._cache[e.id] = e
        self._at[e.location].add(e.id)

    def _cache_drop(self, entity_id: str) -> None:
        old = self._cache.pop(entity_id, None)
        if old is not None:
            self._at[old.location].discard(entity_id)

    def resource_max(self, e: Entity, name: str) -> float:
        spec = self.resource_specs.get(name)
        if spec is None:
            return math.inf
        return float(spec.max(e) if callable(spec.max) else spec.max)

    def _has_resource(self, e: Entity, spec: ResourceSpec) -> bool:
        return not spec.kinds or e.kind in spec.kinds

    def init_resources(self, e: Entity) -> None:
        """Give a new entity the pools its kind has, at their start fraction."""
        for spec in self.resource_specs.values():
            if self._has_resource(e, spec) and spec.name not in e.resources:
                e.resources[spec.name] = self.resource_max(e, spec.name) * spec.start

    def create_character(self, name: str) -> Entity:
        """Register a new player character (with a login token).

        Raises:
            Refuse: the name is invalid or taken.
        """
        cfg = self.settings
        name = " ".join(str(name).split())
        ok = all(c.isalnum() or c in " -_'" for c in name)
        if not (cfg.name_min <= len(name) <= cfg.name_max) or not ok:
            raise Refuse("name.invalid", min=cfg.name_min, max=cfg.name_max)
        taken = any(e.is_player and e.name.lower() == name.lower() for e in self._cache.values())
        if taken or self.store.name_taken(name):
            raise Refuse("name.taken")
        e = Entity.new(cfg.player_kind, name, player=True, location=cfg.start)
        self._spawn(e, "entity.created")
        return self.get(e.id)

    def spawn(
        self,
        kind: str,
        name: str,
        location: str,
        components: Iterable[Component] = (),
    ) -> Entity:
        """Add an NPC (an entity with no login) to the world and save it."""
        e = Entity.new(kind, name, location=location)
        for c in components:
            e.components[type(c).key] = c
        self._spawn(e, "entity.spawned")
        return self.get(e.id)

    def add_entity(self, e: Entity) -> Entity:
        """Add a prepared entity (e.g. an NPC with a fixed id) and save it."""
        self._spawn(e, "entity.spawned")
        return self.get(e.id)

    def _spawn(self, e: Entity, event: str) -> None:
        uow = UnitOfWork(self)
        e.last_tick = uow.now
        e.containers = {c: {} for c in self.settings.containers} if e.is_player else {}
        uow.add(e)
        self.apply(uow, [fx.Emit(event, {}, e.id, e.location)])
        self.init_resources(uow.entity(e.id))
        self.commit(uow)

    # ===== the pipeline ========================================================
    def apply(self, uow: UnitOfWork, effects: Iterable[fx.Effect] | None, depth: int = 0) -> None:
        """Apply effects in order, running event handlers (recursively)."""
        if depth > MAX_DEPTH:
            raise RuntimeError("event handlers recursed too deeply")
        for effect in effects or ():
            for ev in effect.apply(uow):
                self.dispatch(uow, ev, depth)

    def dispatch(self, uow: UnitOfWork, ev: Event, depth: int = 0) -> None:
        """Run every handler for `ev` and apply what they return."""
        handlers = self.handlers.get(ev.name, []) + self.handlers.get("*", [])
        if ev.name == "entity.moved":
            uow.places.update((ev.data["from"], ev.data["to"]))
        for h in handlers:
            actor = None
            if ev.actor and ev.actor not in uow.removed:
                try:
                    actor = uow.entity(ev.actor)
                except KeyError:
                    actor = None
            self.apply(uow, h(Context(self, uow, actor), ev), depth + 1)

    def submit(
        self,
        actor_id: str,
        action: str,
        target: str | None = None,
        args: dict | None = None,
        *,
        limit: bool = True,
    ) -> Result:
        """Run one action for `actor_id` through the whole pipeline.

        Returns a `Result`; a refusal is `ok=False` with a player-facing
        `error`, and nothing changed.
        """
        inst = self.instance_of(actor_id)
        if inst is not None:
            if action in inst.commands:
                return self._instance_act(inst, actor_id, action, target, args or {}, limit)
            if action not in inst.allows:
                return Result(False, self.text("instance.locked"))
        spec = self.actions.get(action)
        if spec is None:
            return Result(False, self.text("action.unknown"))
        uow = UnitOfWork(self)
        try:
            actor = uow.entity(actor_id)
        except KeyError:
            return Result(False, self.text("action.no_actor"))
        try:
            if limit:
                self._rate_limit(actor_id)
            self._catch_up(uow, actor)
            ctx = Context(
                self, uow, actor, action=action, target=target, args=self._args(spec, args)
            )
            self._check(spec, ctx)
            info = {"action": action, "target": target}
            self.apply(uow, [fx.Emit("action.started", info, actor.id, actor.location)])
            effects: list[fx.Effect] = [
                fx.ChangeResource(actor.id, r, -c) for r, c in spec.requires.costs.items()
            ]
            effects += list(spec.resolve(spec.system, ctx) or ())
            if spec.requires.cooldown:
                cd = actor.get(Cooldowns) or Cooldowns()
                ready = cd.ready | {action: uow.now + spec.requires.cooldown}
                effects.append(fx.Modify(actor.id, Cooldowns, {"ready": ready}))
            effects.append(fx.Emit("action.done", info, actor.id, None))
            self.apply(uow, effects)
            self.commit(uow)
            self._close_finished()
            return Result(True, reply=uow.reply)
        except (Refuse, fx.EffectError) as e:
            return Result(False, self.text(e.key, **e.values))

    def submit_text(self, actor_id: str, text: str, *, limit: bool = True) -> Result:
        """Run a typed command ("go gate", "say hi"). Plain text falls back to
        the `default_text_action` setting (room chat by default)."""
        text = " ".join(str(text).split())
        if not text:
            return Result(False, "")
        inst = self.instance_of(actor_id)
        if inst is not None:
            offers = [a for a in inst.affordances(actor_id) if a.enabled]
            want = text.lower()
            for match in (
                lambda a: a.label.lower() == want,
                lambda a: a.label.lower().startswith(want),
            ):
                for a in offers:
                    if match(a):
                        return self.submit(actor_id, a.action, a.target, a.args, limit=limit)
        verb, _, rest = text.partition(" ")
        actor = self.get(actor_id)
        ctx = Context(self, None, actor)
        for spec in self.actions.values():
            if verb.lower() not in spec.verbs:
                continue
            try:
                target, args = self._parse(spec, ctx, rest)
            except Refuse as e:
                return Result(False, self.text(e.key, **e.values))
            return self.submit(actor_id, spec.name, target, args, limit=limit)
        default = self.actions.get(self.settings.default_text_action)
        if default is None or not default.text_arg:
            return Result(False, self.text("command.unknown", verb=verb))
        return self.submit(actor_id, default.name, None, {default.text_arg: text}, limit=limit)

    def _parse(self, spec: ActionSpec, ctx: Context, rest: str) -> tuple[str | None, dict]:
        if spec.parser:
            parsed = spec.parser(spec.system, ctx, rest)
            if parsed is None:
                raise Refuse("command.no_match", verb=spec.verbs[0], what=rest)
            return parsed
        if spec.text_arg:
            return None, {spec.text_arg: rest}
        if not rest:
            return None, {}
        want = rest.lower()
        offers = self._offers(spec, ctx)
        for a in offers:
            if a.label.lower() == want or (a.target or "").lower() == want:
                return a.target, a.args
        for a in offers:
            if a.label.lower().startswith(want):
                return a.target, a.args
        raise Refuse("command.no_match", verb=spec.verbs[0], what=rest)

    def _args(self, spec: ActionSpec, args: dict | None) -> Any:
        if spec.args is None:
            return dict(args or {})
        try:
            return spec.args.model_validate(args or {})
        except ValidationError as e:
            raise Refuse("action.bad_args") from e

    def _rate_limit(self, actor_id: str) -> None:
        burst, rate = self.settings.rate_burst, self.settings.rate_per_second
        now = self.clock()
        tokens, last = self._buckets.get(actor_id, (burst, now))
        tokens = min(burst, tokens + (now - last) * rate)
        if tokens < 1:
            self._buckets[actor_id] = (tokens, now)
            raise Refuse("action.too_fast")
        self._buckets[actor_id] = (tokens - 1, now)

    def _check(self, spec: ActionSpec, ctx: Context) -> None:
        req, actor = spec.requires, ctx.actor
        assert actor is not None
        tags = ctx.location.tags
        for tag, want in req.tags.items():
            have = tags.get(tag)
            if (want is True and not have) or (want is not True and have != want):
                raise NotHere("action.not_here", action=spec.label)
        for tag in req.no_tags:
            if tags.get(tag):
                raise NotHere("action.not_here", action=spec.label)
        for r, cost in req.costs.items():
            if actor.resources.get(r, 0.0) < cost:
                spec_r = self.resource_specs.get(r)
                raise Refuse("action.cost", resource=spec_r.label if spec_r else r)
        for item, qty in req.items.items():
            if actor.count(item) < qty:
                raise Refuse("items.not_enough", item=self.item_name(item))
        if req.cooldown:
            cd = actor.get(Cooldowns)
            ready = cd.ready.get(spec.name, 0.0) if cd else 0.0
            if ready > ctx.now:
                raise Refuse("action.cooldown", seconds=math.ceil(ready - ctx.now))
        for g in self.guards.get(spec.name, []) + self.guards.get("*", []):
            g(ctx)
        for fn in spec.checks:
            fn(spec.system, ctx)

    def _catch_up(self, uow: UnitOfWork, e: Entity) -> None:
        seconds = uow.now - e.last_tick
        if seconds <= 0:
            return
        inst = self.instance_of(e.id)
        if inst is not None and not inst.catch_up:  # the instance owns its members' time
            return
        effects: list[fx.Effect] = []
        for spec in self.resource_specs.values():
            if spec.regen is None or not self._has_resource(e, spec):
                continue
            rate = spec.regen(e) if callable(spec.regen) else spec.regen
            if rate:
                effects.append(fx.ChangeResource(e.id, spec.name, rate * seconds))
        ctx = Context(self, uow, e)
        for fn in self.catch_ups:
            effects += list(fn(ctx, e, seconds) or ())
        e.last_tick = uow.now
        self.apply(uow, effects)

    # ===== commit ================================================================
    def commit(self, uow: UnitOfWork, *, quiet: bool = False) -> Commit:
        """Save a unit of work and tell listeners what changed.

        `quiet` reports only its messages (used for the catch-up a view does,
        so building a view never triggers more view pushes)."""
        records = [self._to_record(e) for e in uow.entities.values()]
        state: dict[str, Any] = {
            f"location:{lid}": self._dump_components(loc.state)
            for lid, loc in uow.locations.items()
        }
        if uow.jobs is not None:
            state["jobs"] = uow.jobs
        for inst in uow.opened:
            uow.record_instance(inst.id, inst.record())
        if uow.records is not None:
            state["instances"] = uow.records
        state |= uow.kv
        for lid in uow.dropped:
            state[f"location:{lid}"] = None
        self.store.commit(records, sorted(uow.removed), state)

        for e in uow.entities.values():
            uow.places.add(e.location)
            self._cache_put(e)
        for i in uow.removed:
            self._minds.pop(i, None)
            self._next_think.pop(i, None)
            old = self._cache.get(i)
            if old is not None:
                uow.places.add(old.location)
            self._cache_drop(i)
            self.online.pop(i, None)
        for lid, loc in uow.locations.items():
            self.locations[lid] = loc
            uow.places.add(lid)
        for lid in uow.dropped:
            self.locations.pop(lid, None)
            self.chat.pop(lid, None)
            uow.places.discard(lid)
        self.kv |= uow.kv
        if uow.jobs is not None:
            self.jobs = uow.jobs
        if uow.records is not None:
            self._records = uow.records
        for inst in uow.opened:
            self.instances[inst.id] = inst
            for eid in inst.members:
                self._seat[eid] = inst.id
            events, inst.events = inst.events, []
            for eid in inst.members:
                uow.messages.append(fx.Message(inst.payload(eid, events), to=(eid,)))

        messages = []
        for m in uow.messages:
            payload = {"id": next(self._ids), "at": uow.now, **m.payload}
            if m.location is not None:
                payload.setdefault("location", m.location)
                if m.keep:
                    hist = self.chat.setdefault(
                        m.location, deque(maxlen=self.settings.chat_history)
                    )
                    hist.append(payload)
                to = [i for i in self.present(m.location) if self._cache[i].is_player]
            else:
                to = list(m.to)
            to = [i for i in to if i not in m.exclude]
            messages.append({"payload": payload, "to": to})

        if quiet:
            commit = Commit(set(), set(), messages)
        else:
            changed = set(uow.entities) | uow.removed | uow.touched
            commit = Commit(changed, uow.places - {""}, messages)
        for fn in self._listeners:
            fn(commit)
        return commit

    def listen(self, fn: Callable[[Commit], None]) -> None:
        """Call `fn(commit)` after every commit (the app pushes views from it)."""
        self._listeners.append(fn)

    # ===== connections and time ===================================================
    def connect(self, entity_id: str) -> None:
        """A player connection opened. The first one emits `entity.connected`."""
        self.get(entity_id)
        self.online[entity_id] = self.online.get(entity_id, 0) + 1
        if self.online[entity_id] == 1:
            self._world_event("entity.connected", entity_id)

    def disconnect(self, entity_id: str) -> None:
        """A player connection closed. The last one emits `entity.disconnected`."""
        n = self.online.get(entity_id, 0) - 1
        if n > 0:
            self.online[entity_id] = n
            return
        self.online.pop(entity_id, None)
        self._world_event("entity.disconnected", entity_id)

    def _world_event(self, name: str, entity_id: str) -> None:
        uow = UnitOfWork(self)
        e = uow.entity(entity_id)
        self._catch_up(uow, e)
        self.apply(uow, [fx.Emit(name, {}, e.id, e.location)])
        self.commit(uow)
        self._close_finished()

    def tick(self) -> None:
        """Run due scheduled events and @every handlers. The app calls this
        about every `tick_seconds`; tests call it directly."""
        uow = UnitOfWork(self)
        due = [j for j in self.jobs if j["at"] <= uow.now]
        handlers = [
            fn for sec, fn in self.ticks if uow.now - self._last_tick.get(fn, -math.inf) >= sec
        ]
        if due or handlers:
            if due:
                uow.jobs = [j for j in self.jobs if j["at"] > uow.now]
            for j in sorted(due, key=lambda j: j["at"]):
                self.apply(uow, [fx.Emit(j["name"], j["data"], j.get("actor"), None)])
            for fn in handlers:
                self._last_tick[fn] = uow.now
                self.apply(uow, fn(Context(self, uow)))
            self.commit(uow)
            self._close_finished()
        self._think_npcs()
        self._sweep_places()

    # ===== NPCs and runtime locations ==============================================
    def controller(self, e: Entity) -> Controller | None:
        """The controller named by an NPC's `Mind` (one object per NPC, rebuilt
        when its `Mind` changes), or None. Pass it to `open_instance` to let
        the same brain fight."""
        mind = e.get(Mind)
        if mind is None or mind.controller not in self.controller_types:
            return None
        sig = (mind.controller, json.dumps(mind.args, sort_keys=True))
        have = self._minds.get(e.id)
        if have is None or have[0] != sig:
            have = (sig, self.controller_types[mind.controller](**mind.args))
            self._minds[e.id] = have
        return have[1]

    def _think_npcs(self) -> None:
        """Ask each due NPC's controller for an action and submit it."""
        now = self.clock()
        for e in list(self._cache.values()):
            mind = e.components.get(Mind.key)
            if e.is_player or not isinstance(mind, Mind) or mind.every <= 0:
                continue
            due = self._next_think.get(e.id)
            if due is None:  # spread first thoughts over one period
                self._next_think[e.id] = now + self.rng.random() * mind.every
                continue
            if due > now:
                continue
            self._next_think[e.id] = now + mind.every
            ctl = self.controller(e)
            if ctl is None or self.instance_of(e.id) is not None:
                continue
            try:
                pick = ctl.think(Context(self, None, e), e)
            except Exception:
                log.exception("controller of %s failed", e.id)
                continue
            if pick is None:
                continue
            action, target, args = (pick, None, {}) if isinstance(pick, str) else pick
            res = self.submit(e.id, action, target, args or None, limit=False)
            if not res.ok:
                log.debug("npc %s: %s refused: %s", e.id, action, res.error)

    def _sweep_places(self) -> None:
        """Remove ephemeral runtime locations with no player online in them."""
        now = self.clock()
        grace = self.settings.place_grace
        empty = [
            lid
            for lid, p in self.kv.get("places", {}).items()
            if p.get("ephemeral")
            and now - p.get("created", 0.0) >= grace
            and lid in self.locations
            and not any(i in self.online for i in self._at.get(lid, ()))
        ]
        if not empty:
            return
        uow = UnitOfWork(self)
        self.apply(uow, [fx.CloseLocation(lid) for lid in empty])
        self.commit(uow)

    # ===== instances ================================================================
    def instance_of(self, entity_id: str) -> Instance | None:
        """The open instance an entity is in, if any."""
        iid = self._seat.get(entity_id)
        return self.instances.get(iid) if iid else None

    def _instance_act(
        self,
        inst: Instance,
        seat: str,
        command: str,
        target: str | None,
        args: dict,
        limit: bool,
    ) -> Result:
        try:
            if limit:
                self._rate_limit(seat)
            if inst.catch_up and seat in inst.members:  # credit time before it changes
                uow = UnitOfWork(self)
                self._catch_up(uow, uow.entity(seat))
                self.commit(uow, quiet=True)
            inst.act(seat, command, target, args)
        except Refuse as e:
            return Result(False, self.text(e.key, **e.values))
        inst.last_active = self.clock()
        if not inst.tick_seconds:
            self._think(inst)
        self._settle(inst, changed=True)
        return Result(True)

    def _think(self, inst: Instance) -> None:
        for seat, ctl in list(inst.controllers.items()):
            if inst.outcome:
                return
            pick: Command | str | None = ctl.decide(inst, seat)
            if pick is None:
                continue
            command, target, args = (pick, None, {}) if isinstance(pick, str) else pick
            try:
                inst.act(seat, command, target, args or {})
            except Refuse:
                continue

    def tick_instances(self, max_steps: int = 50) -> None:
        """Step instances whose clock is due and close idle ones. The app
        calls this many times a second; tests call it directly."""
        now = self.clock()
        for inst in list(self.instances.values()):
            if inst.id not in self.instances:
                continue
            steps = 0
            try:
                if (
                    inst.idle_seconds is not None
                    and not inst.outcome
                    and now - inst.last_active >= inst.idle_seconds
                ):
                    inst.outcome = "abandoned"
                tick = inst.tick_seconds
                while tick and not inst.outcome and inst.next_tick <= now:
                    if steps >= max_steps:  # far behind: drop the backlog
                        inst.next_tick = now + tick
                        break
                    self._think(inst)
                    inst.step()
                    inst.ticks += 1
                    inst.next_tick += tick
                    steps += 1
            except Exception:
                log.exception("instance %s failed", inst.id)
                inst.outcome = "error"
            self._settle(inst, changed=bool(steps))

    def _settle(self, inst: Instance, changed: bool) -> None:
        if inst.outcome:
            self._close(inst)
            return
        events, inst.events = inst.events, []
        if not (changed or events):
            return
        self._publish([(inst.payload(e, events), [e]) for e in inst.members])

    def _close_finished(self) -> None:
        """Close instances whose outcome a world action or handler set."""
        for inst in [i for i in self.instances.values() if i.outcome]:
            if inst.id in self.instances:
                self._close(inst)

    def _publish(self, messages: list[tuple[dict, list[str]]]) -> None:
        """Send messages without a store write (instance updates)."""
        now = self.clock()
        out = [{"payload": {"id": next(self._ids), "at": now, **p}, "to": to} for p, to in messages]
        commit = Commit(set(), set(), out)
        for fn in self._listeners:
            fn(commit)

    def _close(self, inst: Instance) -> None:
        if inst.catch_up:  # credit time up to now while still inside
            uow = UnitOfWork(self)
            for eid in inst.members:
                with contextlib.suppress(KeyError):
                    self._catch_up(uow, uow.entity(eid))
            self.commit(uow, quiet=True)
        self.instances.pop(inst.id, None)
        for eid in inst.members:
            if self._seat.get(eid) == inst.id:
                del self._seat[eid]
        events, inst.events = inst.events, []

        def run(with_result: bool) -> None:
            uow = UnitOfWork(self)
            for eid in inst.members:
                with contextlib.suppress(KeyError):
                    uow.entity(eid).last_tick = uow.now
            if with_result:
                self.apply(uow, inst.close(Context(self, uow)))
            data = {"instance": inst.id, "type": inst.type, "outcome": inst.outcome}
            self.apply(uow, [fx.Emit("instance.closed", data, eid) for eid in inst.members])
            uow.record_instance(inst.id, None)
            for eid in inst.members:
                payload = inst.payload(eid, events, closed=True)
                uow.messages.append(fx.Message(payload, to=(eid,)))
            self.commit(uow)

        try:
            run(True)
        except (Refuse, fx.EffectError, KeyError):
            log.exception("closing instance %s failed; closing without its result", inst.id)
            run(False)

    def _recover_instances(self) -> None:
        """Close instances that were open when the process stopped."""
        if not self._records:
            return
        uow = UnitOfWork(self)
        for rec in self._records.values():
            reg = self.instance_types.get(rec.get("type", ""))
            members = [m for m in rec.get("members", {}) if self.exists(m)]
            if reg is not None:
                self.apply(uow, reg[0].recover(Context(self, uow), rec))
            data = {"instance": rec.get("id"), "type": rec.get("type"), "outcome": "abandoned"}
            self.apply(uow, [fx.Emit("instance.closed", data, m) for m in members])
            uow.record_instance(rec.get("id", ""), None)
        self.commit(uow)

    def exists(self, entity_id: str) -> bool:
        """Whether an entity with this id exists (committed)."""
        try:
            self.get(entity_id)
        except KeyError:
            return False
        return True

    # ===== views ====================================================================
    def view(self, entity_id: str) -> dict:
        """Everything one viewer's client shows: themselves, the scene, what
        they can do, and each system's part."""
        uow = UnitOfWork(self)
        self._catch_up(uow, uow.entity(entity_id))
        self.commit(uow, quiet=True)
        e = self.get(entity_id)
        ctx = Context(self, None, e)
        loc = self.locations[e.location]
        d = loc.definition
        present = []
        for i in self.present(loc.id):
            if i == e.id:
                continue
            other = self._cache[i]
            entry = {"id": other.id, "name": other.name, "kind": other.kind}
            for s in self.systems:
                entry |= s.presence(ctx, other) or {}
            present.append(entry)
        systems = {}
        for s in self.systems:
            v = s.view(ctx)
            if v is not None:
                systems[s.name] = v
        return {
            "protocol": PROTOCOL,
            "you": {
                "id": e.id,
                "name": e.name,
                "kind": e.kind,
                "resources": {
                    name: {
                        "value": round(value, 2),
                        "max": self.resource_max(e, name),
                        "label": self.resource_specs[name].label
                        if name in self.resource_specs
                        else name,
                    }
                    for name, value in e.resources.items()
                },
                "containers": e.containers,
                "journal": e.journal[-12:],
                "journal_end": e.journal_count,
            },
            "scene": {
                "id": loc.id,
                "name": d.name,
                "desc": d.desc,
                "art": d.art or loc.id,
                "tags": d.tags,
                "exits": [{"id": x, "name": self.locations[x].name} for x in d.exits],
                "present": present,
                "chat": list(self.chat.get(loc.id, ())),
            },
            "affordances": [a.to_dict() for a in self.affordances(ctx)],
            "instance": self.instance_view(e.id),
            "systems": systems,
        }

    def instance_view(self, entity_id: str) -> dict | None:
        """The instance part of an entity's view (None when not in one)."""
        inst = self.instance_of(entity_id)
        if inst is None:
            return None
        return {
            "id": inst.id,
            "kind": inst.type,
            "view": inst.view(entity_id),
            "affordances": [a.to_dict() for a in inst.affordances(entity_id)],
            "outcome": inst.outcome,
        }

    def _offers(self, spec: ActionSpec, ctx: Context) -> list[Affordance]:
        if spec.affords is not None:
            return list(spec.affords(spec.system, ctx) or ())
        if spec.affordance:
            return [Affordance(spec.name, spec.label)]
        return []

    def affordances(self, ctx: Context) -> list[Affordance]:
        """What `ctx.actor` can do now. Actions refused for the place
        (`Requires.tags`) are left out; other refusals are greyed out."""
        out = []
        inst = self.instance_of(ctx.actor.id) if ctx.actor else None
        for spec in self.actions.values():
            if inst is not None and spec.name not in inst.allows:
                continue
            for a in self._offers(spec, ctx):
                a.action = spec.name
                a.group = a.group or spec.group
                a.icon = a.icon or spec.icon
                try:
                    args = self._args(spec, a.args)
                    probe = Context(
                        self, None, ctx.actor, action=spec.name, target=a.target, args=args
                    )
                    self._check(spec, probe)
                except NotHere:
                    continue
                except Refuse as r:
                    a.enabled, a.reason = False, self.text(r.key, **r.values)
                out.append(a)
        return out

    def content_view(self) -> dict:
        """Static data for clients: labels for items, resources and actions."""
        systems = {}
        for s in self.systems:
            v = s.content_view()
            if v is not None:
                systems[s.name] = v
        return {
            "protocol": PROTOCOL,
            "items": {
                i: {"name": d.name, "desc": d.desc} for i, d in self.content.all("items").items()
            },
            "resources": {n: {"label": r.label} for n, r in self.resource_specs.items()},
            "actions": {
                n: {"label": a.label, "group": a.group, "icon": a.icon, "verbs": list(a.verbs)}
                for n, a in self.actions.items()
            },
            "systems": systems,
        }

    # ===== records ===================================================================
    def _dump_components(self, comps: dict[str, Component]) -> dict:
        return {
            k: {"v": type(c).version, "data": c.model_dump(mode="json")} for k, c in comps.items()
        }

    def _load_components(self, raw: dict) -> tuple[dict[str, Component], dict[str, dict]]:
        comps, unknown = {}, {}
        for key, blob in raw.items():
            cls = self.components.get(key)
            if cls is None:
                unknown[key] = blob
                continue
            data, v = blob.get("data", {}), blob.get("v", 1)
            if v < cls.version:
                data = cls.migrate(data, v)
            comps[key] = cls.model_validate(data)
        return comps, unknown

    def _to_record(self, e: Entity) -> dict:
        return {
            "id": e.id,
            "kind": e.kind,
            "name": e.name,
            "token": e.token,
            "data": {
                "location": e.location,
                "last_tick": e.last_tick,
                "resources": e.resources,
                "containers": e.containers,
                "journal": e.journal,
                "journal_count": e.journal_count,
                "components": self._dump_components(e.components) | e.unknown,
            },
        }

    def _from_record(self, rec: dict) -> Entity:
        d = rec["data"]
        comps, unknown = self._load_components(d.get("components", {}))
        location = d.get("location", "")
        if location not in self.locations:  # a location removed from the data since
            location = self.settings.start
        return Entity(
            id=rec["id"],
            kind=rec["kind"],
            name=rec["name"],
            token=rec["token"],
            location=location,
            last_tick=d.get("last_tick", 0.0),
            components=comps,
            resources=dict(d.get("resources", {})),
            containers={k: dict(v) for k, v in d.get("containers", {}).items()},
            journal=list(d.get("journal", [])),
            journal_count=d.get("journal_count", 0),
            unknown=unknown,
        )
