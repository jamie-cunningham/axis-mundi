"""Flow kit: real-time combat with one press per technique and a global cooldown.

A fight is an instance (type `"flow"`) between two sides. Either side can be
a player, an NPC entity with a controller, or a foe made from a `[foes.<id>]`
definition; the rules never ask which.

One press, one technique
    A press is queued on the fighter. On the next tick, if the fighter is free
    (not recovering, casting or stunned) and the technique is usable, it
    starts. A press made while busy waits up to `buffer_seconds`; the newest
    press replaces older ones.

Resolution order inside one tick
    1. Expire statuses and defense windows that ended.
    2. Start queued techniques: pay energy, set recovery and cooldown, open
       defense windows, begin casts (the opponent sees the cast bar, or the
       `disguise`). Instant techniques fire now.
    3. Casts whose bar has filled fire now.
    4. Movement from everything that fired; opposite moves cancel.
    5. Hits: reach, the defender's open `defense` multiplier by the attack's
       `kind`, statuses' `damage_taken_mult`, power ratio, the attacker's
       per-technique `damage_mult`, `damage_scale`. Reactions: `on_defend`
       statuses, `interrupts` breaks casts, any hit breaks a `fragile` cast.
    6. Techniques with `baits` check the opponent's open defense.
    7. Energy regeneration and gains, flee rolls.

Data (all ids, kinds, ranges and numbers are the game's):

    [settings.flow]
    tick_seconds = 0.5
    ranges = ["near", "far"]       # closest first
    start_range = "far"
    health = "hp"                  # resource names the fight reads/writes
    energy = "energy"
    starting_kit = ["strike", "guard"]
    encounter_event = "encounter"  # optional: open a fight on this event
    defeat_event = "entity.died"   # emitted for an entity that loses

    [techniques.strike]
    name = "Strike"
    kind = "strike"                # matched by defense / on_defend / baits
    damage = 8
    interrupts = true
    recovery = 1.0

    [statuses.staggered]
    name = "Staggered"
    stun = true
    seconds = 1.5

    [foes.wolf]
    name = "Wolf"
    health = 40
    energy = 20
    kit = ["strike"]
    ai = { weights = { strike = 3 }, read = 0.4 }

When a fight closes, each member entity's health and energy (and whether it
was on auto-play, in the `Kit` component) are written back and `flow.ended` is emitted for it with `{"instance", "result"` (`won`,
`lost`, `fled`)`, "foes", "opponents", "uses"}`. Games give loot, mastery or
experience from that event. A game changes how an entity fights (power, kit,
per-technique damage) by subclassing `Flow` and overriding `fighter`.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..context import Context
from ..effects import Effect, EffectError, Emit
from ..entity import Entity
from ..events import Event
from ..instance import Controller, Instance
from ..schema import Component, Definition, Ref, Settings
from ..system import Affordance, Refuse, System, on

# ----- data ---------------------------------------------------------------------


class TechniqueDef(Definition):
    """`[techniques.<id>]`: one thing a fighter can do. Times are seconds."""

    name: str
    desc: str = ""
    icon: str = ""
    kind: str = ""
    category: str = ""
    cost: float = 0
    gain: float = 0
    damage: float = 0
    reach: list[str] | None = None  # ranges it hits at (default: the closest)
    move: str | None = None  # range it moves the fight to
    interrupts: bool = False
    defense: dict[str, float] = Field(default_factory=dict)  # attack kind -> multiplier
    on_defend: dict[str, Ref("statuses")] = Field(default_factory=dict)
    baits: dict[str, Ref("statuses")] = Field(default_factory=dict)
    flee_chance: float = 0.0
    airborne: bool = False
    cast: float = 0.0
    recovery: float | None = None
    cooldown: float = 0.0
    active: float = 0.0
    uninterruptible: bool = False
    fragile: bool = False
    disguise: Ref("techniques") | None = None
    tell: str = ""


class StatusDef(Definition):
    """`[statuses.<id>]`: a timed condition on a fighter."""

    name: str
    desc: str = ""
    damage_taken_mult: float = 1.0
    stun: bool = False  # can't act; breaks casts
    seconds: float = 1.5


class AiProfile(BaseModel):
    """How a controller fights.

    Attributes:
        weights: base preference per technique when choosing freely.
        read: chance to recognise and answer a cast bar.
        react: [lo, hi] reaction delay in ticks.
        pace: chance per free tick to start something.
        bluff: extra weight on techniques with `baits`.
    """

    model_config = ConfigDict(extra="forbid")

    weights: dict[str, float] = Field(default_factory=dict)
    read: float = 0.3
    react: tuple[int, int] = (1, 2)
    pace: float = 0.5
    bluff: float = 0.0


class FoeDef(Definition):
    """`[foes.<id>]`: an opponent made from data (not a persistent entity)."""

    name: str
    desc: str = ""
    art: str = ""
    health: float
    energy: float = 0
    power: float = 1.0
    kit: list[Ref("techniques")]
    ai: AiProfile = Field(default_factory=AiProfile)
    can_flee: bool = False


class FlowSettings(Settings):
    """`[settings.flow]`."""

    tick_seconds: float = 0.5
    default_recovery: float = 1.0
    buffer_seconds: float = 1.0
    energy_regen: float = 1.0
    damage_scale: float = 1.0
    ranges: list[str] = Field(default_factory=lambda: ["near", "far"])
    start_range: str = ""  # default: the farthest
    start_energy_fraction: float = 0.6  # foes start with this much energy
    health: str = "hp"
    energy: str = "energy"
    starting_kit: list[Ref("techniques")] = Field(default_factory=list)
    encounter_event: str = ""
    encounter_key: str = "foe"
    defeat_event: str = "entity.died"
    auto_fill: AiProfile = Field(
        default_factory=lambda: AiProfile(read=0.25, react=(2, 3), pace=0.6)
    )


class Kit(Component):
    """The techniques an entity knows, and whether it fights on auto-play."""

    techniques: list[str] = Field(default_factory=list)
    auto: bool = False


# ----- fighters -----------------------------------------------------------------


@dataclass
class Cast:
    technique: str
    shown: str  # what the opponent sees (differs for disguised techniques)
    started: int
    release: int


@dataclass
class Fighter:
    """One side of a fight. Players, NPC entities and foes use the same shape."""

    seat: str
    side: str
    name: str
    hp: float
    max_hp: float
    energy: float
    max_energy: float
    kit: list[str]
    power: float = 1.0
    damage_mult: dict[str, float] = field(default_factory=dict)
    can_flee: bool = True
    auto: bool = False  # starts on auto-play
    entity: str | None = None
    foe: str | None = None
    desc: str = ""
    art: str = ""
    uses: dict[str, int] = field(default_factory=dict)
    ready_at: int = 0
    recovery_total: int = 0
    cooldowns: dict[str, int] = field(default_factory=dict)
    cast: Cast | None = None
    defending: str | None = None
    defend_until: int = -1
    airborne_until: int = -1
    statuses: dict[str, int] = field(default_factory=dict)
    queued: str | None = None
    queued_at: int = 0

    @property
    def alive(self) -> bool:
        return self.hp > 0


# ----- the fight ----------------------------------------------------------------


class FlowFight(Instance):
    """A Flow fight between two fighters (instance type `"flow"`).

    Params: `foes` (foe definition ids for the side `foe_side`, default
    `"foes"`), optional `range`.
    """

    commands = ("use", "auto")

    def open(self, ctx: Context):
        cfg: FlowSettings = self.config
        self.tick_seconds = cfg.tick_seconds
        self.techniques: dict[str, TechniqueDef] = ctx.content.all("techniques")
        self.statuses: dict[str, StatusDef] = ctx.content.all("statuses")
        self.range: str = self.params.get("range") or cfg.start_range or cfg.ranges[-1]
        self.fighters: dict[str, Fighter] = {}
        flow: Flow = self.system  # type: ignore[assignment]
        for m in self.members.values():
            f = flow.fighter(ctx, ctx.entity(m.entity), m.side)
            self.fighters[m.entity] = f
            if f.auto:
                self.controllers.setdefault(m.entity, FlowBrain(cfg.auto_fill))
        foes: dict[str, FoeDef] = ctx.content.all("foes")
        side = self.params.get("foe_side", "foes")
        for n, fid in enumerate(self.params.get("foes", ())):
            seat = f"foe:{fid}:{n}"
            self.fighters[seat] = flow.foe_fighter(foes[fid], seat, side)
            self.controllers.setdefault(seat, FlowBrain(foes[fid].ai))
        if len(self.fighters) != 2 or len({f.side for f in self.fighters.values()}) != 2:
            raise EffectError("A Flow fight needs exactly two fighters on two sides.")
        self.results: dict[str, str] = {}

    # ----- helpers -----------------------------------------------------------
    def t(self, seconds: float) -> int:
        """Seconds -> whole ticks, rounding up (nonzero is at least 1 tick)."""
        if seconds <= 0:
            return 0
        return max(1, math.ceil(seconds / self.config.tick_seconds - 1e-9))

    def opponent(self, seat: str) -> Fighter:
        return next(f for s, f in self.fighters.items() if s != seat)

    def reach(self, tech: TechniqueDef) -> list[str]:
        return tech.reach if tech.reach is not None else self.config.ranges[:1]

    def stunned(self, f: Fighter) -> bool:
        return any(self.statuses[s].stun for s in f.statuses)

    def busy(self, f: Fighter) -> bool:
        return f.cast is not None or self.ticks < f.ready_at or self.stunned(f)

    def usable(self, f: Fighter, tid: str) -> bool:
        if tid not in f.kit or tid not in self.techniques:
            return False
        tech = self.techniques[tid]
        if tech.flee_chance and not f.can_flee:
            return False
        return f.energy >= tech.cost and f.cooldowns.get(tid, 0) <= self.ticks

    def press(self, seat: str, tid: str) -> None:
        f = self.fighters[seat]
        if tid not in f.kit:
            raise Refuse("flow.unknown")
        f.queued, f.queued_at = tid, self.ticks

    # ----- commands ------------------------------------------------------------
    def act(self, seat: str, command: str, target: str | None, args: dict) -> None:
        if self.fighters.get(seat) is None:
            raise Refuse("flow.not_fighting")
        if command == "use":
            self.press(seat, str(args.get("technique") or target or ""))
        elif command == "auto":
            if args.get("on", seat not in self.controllers):
                self.controllers[seat] = FlowBrain(self.config.auto_fill)
            else:
                self.controllers.pop(seat, None)

    # ----- one tick ------------------------------------------------------------
    def step(self) -> None:
        now, cfg = self.ticks, self.config
        T, S = self.techniques, self.statuses
        seats = list(self.fighters)
        firing: list[tuple[str, TechniqueDef]] = []

        # 1. Expiry.
        for f in self.fighters.values():
            f.statuses = {s: end for s, end in f.statuses.items() if end > now}
            if f.defend_until < now:
                f.defending = None

        # 2. Starts.
        for seat in seats:
            f = self.fighters[seat]
            if f.queued is None:
                continue
            if now - f.queued_at > self.t(cfg.buffer_seconds):
                f.queued = None
                continue
            if self.busy(f):
                continue
            tid, f.queued = f.queued, None
            if not self.usable(f, tid):
                self.emit("fizzle", who=seat, technique=tid)
                continue
            tech = T[tid]
            f.energy -= tech.cost
            f.uses[tid] = f.uses.get(tid, 0) + 1
            cast = self.t(tech.cast)
            rec = self.t(cfg.default_recovery if tech.recovery is None else tech.recovery)
            f.ready_at, f.recovery_total = now + cast + rec, cast + rec
            if tech.cooldown:
                f.cooldowns[tid] = now + self.t(tech.cooldown)
            if tech.active:
                f.defending = tid if tech.defense else None
                f.defend_until = now + self.t(tech.active) - 1
                if tech.airborne:
                    f.airborne_until = f.defend_until
            if cast:
                f.cast = Cast(tid, tech.disguise or tid, now, now + cast)
                self.emit("cast", who=seat, technique=tid, shown=f.cast.shown)
            else:
                self.emit("use", who=seat, technique=tid)
                firing.append((seat, tech))

        # 3. Releases.
        for seat in seats:
            f = self.fighters[seat]
            if f.cast and f.cast.release == now:
                tech = T[f.cast.technique]
                f.cast = None
                self.emit("release", who=seat, technique=tech.id)
                firing.append((seat, tech))

        # 4. Movement.
        moves = {tech.move for _, tech in firing if tech.move}
        if len(moves) == 1:
            new = moves.pop()
            if new != self.range:
                self.range = new
                self.emit("range", who=None, range=new)

        # 5. Hits.
        new_status: dict[str, dict[str, float]] = {s: {} for s in seats}
        for seat, tech in firing:
            if not tech.damage:
                continue
            att, dfd = self.fighters[seat], self.opponent(seat)
            if self.range not in self.reach(tech):
                self.emit("miss", who=seat, technique=tech.id, reason="range")
                continue
            mult = 1.0
            guard = T[dfd.defending] if dfd.defending else None
            if guard is not None:
                mult *= guard.defense.get(tech.kind, 1.0)
            for s in dfd.statuses:
                mult *= S[s].damage_taken_mult
            dmg = tech.damage * cfg.damage_scale * mult * att.power / max(dfd.power, 1e-9)
            dmg = max(0, round(dmg * att.damage_mult.get(tech.id, 1.0)))
            if mult == 0 and guard is not None:
                self.emit("evade", who=dfd.seat, technique=guard.id, against=tech.id)
            dfd.hp -= dmg
            if dmg or mult:
                self.emit("hit", who=seat, technique=tech.id, damage=dmg)
            if guard is not None and tech.kind in guard.on_defend:
                status = guard.on_defend[tech.kind]
                new_status[seat][status] = S[status].seconds
                self.emit("parry", who=dfd.seat, technique=guard.id, status=status)
            if dfd.cast and dmg > 0:
                casting = T[dfd.cast.technique]
                if not casting.uninterruptible and (tech.interrupts or casting.fragile):
                    self.emit("interrupted", who=dfd.seat, technique=casting.id)
                    dfd.cast = None
                    dfd.ready_at = now + self.t(cfg.default_recovery)
                    dfd.recovery_total = self.t(cfg.default_recovery)

        # 6. Baits, checked as the bait fires.
        for seat, tech in firing:
            if not tech.baits:
                continue
            dfd = self.opponent(seat)
            theirs = T[dfd.defending] if dfd.defending else None
            status = tech.baits.get(theirs.kind) if theirs else None
            if status:
                new_status[dfd.seat][status] = S[status].seconds
                self.emit("baited", who=seat, technique=tech.id, status=status)
            else:
                self.emit("bait_ignored", who=seat, technique=tech.id)

        # Apply statuses; a stun breaks casts.
        for seat, added in new_status.items():
            f = self.fighters[seat]
            for s, secs in added.items():
                f.statuses[s] = now + 1 + self.t(secs)
                if S[s].stun and f.cast and not T[f.cast.technique].uninterruptible:
                    self.emit("interrupted", who=seat, technique=f.cast.technique)
                    f.cast = None

        # 7. Energy, flee.
        fled = None
        for seat in seats:
            f = self.fighters[seat]
            f.energy += cfg.energy_regen * cfg.tick_seconds
            for k, tech in firing:
                if k != seat:
                    continue
                f.energy += tech.gain
                if tech.flee_chance:
                    if self.world.rng.random() < tech.flee_chance:
                        self.emit("fled", who=seat)
                        fled = fled or seat
                    else:
                        self.emit("flee_failed", who=seat)
            f.energy = max(0.0, min(f.max_energy, f.energy))
            f.hp = max(0, f.hp)

        self._decide(fled)

    def _decide(self, fled: str | None) -> None:
        if fled is not None:
            self.results = {s: "fled" if s == fled else "escaped" for s in self.fighters}
            self.outcome = "fled"
            return
        down = [s for s, f in self.fighters.items() if not f.alive]
        if not down:
            return
        if len(down) == 2:
            self.results = dict.fromkeys(self.fighters, "lost")
            self.outcome = "draw"
            return
        winner = self.opponent(down[0])
        self.results = {s: "won" if s == winner.seat else "lost" for s in self.fighters}
        self.outcome = winner.side

    # ----- presentation --------------------------------------------------------
    def public(self, f: Fighter, *, own: bool) -> dict:
        tick = self.config.tick_seconds
        now = self.ticks
        cast = None
        if f.cast:
            shown = self.techniques[f.cast.technique if own else f.cast.shown]
            cast = {
                "technique": shown.id,
                "name": shown.name,
                "tell": shown.tell,
                "total": (f.cast.release - f.cast.started) * tick,
                "left": max(0, f.cast.release - now) * tick,
                "uninterruptible": shown.uninterruptible,
            }
        out: dict[str, Any] = {
            "seat": f.seat,
            "side": f.side,
            "name": f.name,
            "desc": f.desc,
            "art": f.art,
            "foe": f.foe,
            "hp": f.hp,
            "max_hp": f.max_hp,
            "energy": int(f.energy),
            "max_energy": f.max_energy,
            "statuses": {s: max(0, end - now) * tick for s, end in f.statuses.items()},
            "cast": cast,
            "defending": f.defending if now <= f.defend_until else None,
            "airborne": now <= f.airborne_until,
        }
        if own:
            out["ready_in"] = max(0, f.ready_at - now) * tick
            out["recovery"] = f.recovery_total * tick
            out["cooldowns"] = {
                a: (end - now) * tick for a, end in f.cooldowns.items() if end > now
            }
            out["queued"] = f.queued
        return out

    def view(self, viewer: str) -> dict:
        me = self.fighters.get(viewer)
        if me is None:
            return {}
        return {
            "tick": self.ticks,
            "tick_seconds": self.config.tick_seconds,
            "range": self.range,
            "me": self.public(me, own=True),
            "foe": self.public(self.opponent(viewer), own=False),
            "available": [t for t in me.kit if self.usable(me, t)],
            "locked": self.busy(me),
            "auto": viewer in self.controllers,
            "result": self.results.get(viewer),
        }

    def visible(self, viewer: str, events: list[dict]) -> list[dict]:
        out = []
        for e in events:
            e = dict(e)
            who = e.pop("who", None)
            e["side"] = None if who is None else ("me" if who == viewer else "foe")
            if who != viewer and e["type"] == "cast":
                e["technique"] = e["shown"]  # never leak a disguise
            e.pop("shown", None)
            out.append(e)
        return out

    def affordances(self, viewer: str) -> list[Affordance]:
        me = self.fighters.get(viewer)
        if me is None:
            return []
        out = []
        for tid in me.kit:
            tech = self.techniques.get(tid)
            if tech is None:
                continue
            ok = self.usable(me, tid)
            out.append(
                Affordance(
                    "use",
                    tech.name,
                    args={"technique": tid},
                    group=tech.category or "flow",
                    icon=tech.icon,
                    enabled=ok,
                    reason="" if ok else self.text("flow.not_ready"),
                )
            )
        auto = viewer in self.controllers
        label = self.text("flow.auto_off" if auto else "flow.auto_on")
        out.append(Affordance("auto", label, args={"on": not auto}, group="flow.auto"))
        return out

    # ----- result --------------------------------------------------------------
    def close(self, ctx: Context):
        cfg: FlowSettings = self.config
        out: list[Effect] = []
        if not self.results:  # abandoned or failed: the world is left as it was
            return out
        for seat, f in self.fighters.items():
            if f.entity is None:
                continue
            others = [o for s, o in self.fighters.items() if s != seat]
            result = self.results.get(seat, "lost")
            out += [
                ctx.resource(f.entity, cfg.health, set=f.hp),
                ctx.resource(f.entity, cfg.energy, set=f.energy),
                ctx.modify(f.entity, Kit, auto=seat in self.controllers),
                ctx.journal(f.entity, f"flow.{result}", foe=others[0].name if others else ""),
                Emit(
                    "flow.ended",
                    {
                        "instance": self.id,
                        "result": result,
                        "foes": [o.foe for o in others if o.foe],
                        "opponents": [o.entity for o in others if o.entity],
                        "uses": dict(f.uses),
                    },
                    f.entity,
                    ctx.entity(f.entity).location,
                ),
            ]
            if result == "lost" and cfg.defeat_event:
                where = ctx.entity(f.entity).location
                out.append(Emit(cfg.defeat_event, {"cause": "flow"}, f.entity, where))
        return out


# ----- the controller -------------------------------------------------------------


def _weighted(rng: random.Random, weights: dict[str, float]) -> str | None:
    items = [(k, w) for k, w in weights.items() if w > 0]
    if not items:
        return None
    r = rng.uniform(0, sum(w for _, w in items))
    for k, w in items:
        r -= w
        if r <= 0:
            return k
    return items[-1][0]


class FlowBrain(Controller):
    """An NPC (or auto-fill) controller for Flow fights.

    It sees what a player sees: the opponent's cast bar (which may be a
    disguise), the range, statuses and its own timers. Each cast is read with
    probability `read`, and the answer lands `react` ticks later, so a feint
    or a fast cast can beat it.
    """

    def __init__(self, profile: AiProfile):
        self.p = profile
        self.read_cast: tuple[int, int] | None = None  # (their cast start, tick to act)
        self.answer: str | None = None

    def decide(self, inst: Instance, seat: str):
        fight: FlowFight = inst  # type: ignore[assignment]
        me = fight.fighters[seat]
        if me.queued or fight.busy(me):
            return None
        pick = self._pick(fight, me, fight.opponent(seat))
        return ("use", None, {"technique": pick}) if pick else None

    def _usable(self, fight: FlowFight, me: Fighter) -> list[str]:
        return [t for t in me.kit if fight.usable(me, t) and not fight.techniques[t].flee_chance]

    def _answer(self, fight: FlowFight, me: Fighter, them: Fighter) -> str | None:
        assert them.cast is not None
        rng, T, ranges = fight.world.rng, fight.techniques, fight.config.ranges
        shown = T[them.cast.shown]
        left = them.cast.release - fight.ticks
        opts = self._usable(fight, me)

        def find(pred) -> str | None:
            hits = [t for t in opts if pred(T[t])]
            return rng.choice(hits) if hits else None

        if not shown.uninterruptible and left >= 1:
            strike = find(
                lambda a: a.interrupts and a.damage and fight.range in fight.reach(a) and not a.cast
            )
            if strike is None:
                strike = find(lambda a: a.interrupts and a.damage and a.move == ranges[0])
            if strike and rng.random() < 0.6:
                return strike
        best, best_mult = None, 1.0
        for t in opts:
            a = T[t]
            if not a.active:
                continue
            m = a.defense.get(shown.kind, 1.0)
            if a.move and a.move != fight.range and a.move not in fight.reach(shown):
                m = 0.0  # stepping out of its reach
            if m < best_mult:
                best, best_mult = t, m
        return best

    def _pick(self, fight: FlowFight, me: Fighter, them: Fighter) -> str | None:
        rng, T, now = fight.world.rng, fight.techniques, fight.ticks
        if them.cast and (self.read_cast is None or self.read_cast[0] != them.cast.started):
            self.read_cast = (them.cast.started, now + rng.randint(*self.p.react))
            self.answer = None
            if rng.random() < self.p.read:
                self.answer = self._answer(fight, me, them)
        if them.cast and self.answer and self.read_cast:
            a = T[self.answer]
            act_at = self.read_cast[1]
            if a.active:  # time the window to cover the release
                act_at = max(act_at, them.cast.release - fight.t(a.active) + 1)
            if now >= act_at:
                answer, self.answer = self.answer, None
                return answer
            return None
        if rng.random() > self.p.pace:
            return None
        opts = self._usable(fight, me)
        if not opts:
            return None
        ranges = fight.config.ranges
        here = ranges.index(fight.range) if fight.range in ranges else 0
        w = {t: float(self.p.weights.get(t, 0.5)) for t in opts}
        for t in opts:
            a = T[t]
            closer = a.move in ranges and ranges.index(a.move) < here
            if a.damage and fight.range not in fight.reach(a) and not closer:
                w[t] *= 0.1
            if a.move and a.move == fight.range and not a.damage:
                w[t] *= 0.05
            if closer:
                w[t] *= 4.0
            if a.defense and a.active and not them.cast:
                w[t] *= 0.3  # defending at nothing wastes tempo
            if a.baits:
                w[t] *= 1 + 3 * self.p.bluff
            if a.gain and me.energy < me.max_energy * 0.3:
                w[t] *= 3.0
        return _weighted(rng, w)


# ----- the system -------------------------------------------------------------------


class Flow(System):
    """The Flow kit. Subclass it and override `fighter` to change how an
    entity fights (power from progression, class kits, mastery)."""

    name = "flow"
    components = (Kit,)
    definitions = {"techniques": TechniqueDef, "statuses": StatusDef, "foes": FoeDef}
    settings = FlowSettings
    instances = {"flow": FlowFight}
    texts = {
        "flow.unknown": "You don't know that technique.",
        "flow.not_fighting": "You are not fighting.",
        "flow.not_ready": "Not ready.",
        "flow.auto_on": "Auto",
        "flow.auto_off": "Manual",
        "flow.won": "You defeat the {foe}.",
        "flow.lost": "The {foe} defeats you.",
        "flow.fled": "You escape from the {foe}.",
        "flow.escaped": "The {foe} gets away.",
        "flow.no_foe": "Nothing to fight.",
        "flow.encounter": "A {foe} blocks your path!",
    }

    def validate(self, content) -> list[str]:
        cfg: FlowSettings = content.settings[self.name]
        ranges = set(cfg.ranges)
        problems = []
        if cfg.start_range and cfg.start_range not in ranges:
            problems.append(f"settings.flow start_range {cfg.start_range!r} is not in ranges")
        for tid, t in content.all("techniques").items():
            for r in [*(t.reach or []), *([t.move] if t.move else [])]:
                if r not in ranges:
                    problems.append(f"techniques.{tid}: unknown range {r!r}")
        return problems

    def fighter(self, ctx: Context, entity: Entity, side: str) -> Fighter:
        """Build an entity's fighter. Override to add power, mastery, gear."""
        cfg: FlowSettings = self.config
        kit = entity.get(Kit)
        known = self.world.content.all("techniques")
        techniques = kit.techniques if kit else cfg.starting_kit
        return Fighter(
            seat=entity.id,
            side=side,
            name=entity.name,
            hp=entity.resources.get(cfg.health, 0.0),
            max_hp=ctx.max(entity, cfg.health),
            energy=entity.resources.get(cfg.energy, 0.0),
            max_energy=ctx.max(entity, cfg.energy),
            kit=[t for t in techniques if t in known],  # data may have dropped some
            entity=entity.id,
            auto=bool(kit and kit.auto),
        )

    def foe_fighter(self, foe: FoeDef, seat: str, side: str) -> Fighter:
        """Build a fighter from a foe definition."""
        cfg: FlowSettings = self.config
        return Fighter(
            seat=seat,
            side=side,
            name=foe.name,
            hp=foe.health,
            max_hp=foe.health,
            energy=round(foe.energy * cfg.start_energy_fraction),
            max_energy=foe.energy,
            kit=list(foe.kit),
            power=foe.power,
            can_flee=foe.can_flee,
            foe=foe.id,
            desc=foe.desc,
            art=foe.art or foe.id,
        )

    def fight(self, ctx: Context, entity: Entity | str, foe: str, side: str = "players"):
        """An effect that opens a fight between an entity and a foe."""
        eid = entity if isinstance(entity, str) else entity.id
        if foe not in ctx.content.all("foes"):
            raise Refuse("flow.no_foe")
        return ctx.open_instance("flow", {side: [eid]}, foes=[foe])

    def setup(self) -> None:
        cfg: FlowSettings = self.config
        if cfg.encounter_event:
            self.world.handlers[cfg.encounter_event].append(self._encounter)

    def _encounter(self, ctx: Context, ev: Event):
        foe = ev.data.get(self.config.encounter_key)
        if not foe or ev.actor is None:
            return None
        name = ctx.content.all("foes")[foe].name if foe in ctx.content.all("foes") else foe
        return [self.fight(ctx, ev.actor, foe), ctx.journal(ev.actor, "flow.encounter", foe=name)]

    @on("entity.created")
    def _starting_kit(self, ctx: Context, ev: Event):
        cfg: FlowSettings = self.config
        if cfg.starting_kit and ctx.actor is not None and ctx.actor.get(Kit) is None:
            return [ctx.attach(ctx.actor, Kit(techniques=list(cfg.starting_kit)))]
        return None

    def view(self, ctx: Context) -> dict | None:
        """The viewer's kit (techniques known) and auto-play preference."""
        me = ctx.actor
        if me is None:
            return None
        kit = me.get(Kit)
        known = self.world.content.all("techniques")
        techniques = kit.techniques if kit else self.config.starting_kit
        return {"kit": [t for t in techniques if t in known], "auto": bool(kit and kit.auto)}

    def content_view(self) -> dict:
        cfg: FlowSettings = self.config
        techs = self.world.content.all("techniques")
        return {
            "ranges": cfg.ranges,
            "energy": cfg.energy,
            "health": cfg.health,
            "techniques": {
                tid: {
                    "name": t.name,
                    "desc": t.desc,
                    "icon": t.icon,
                    "category": t.category,
                    "kind": t.kind,
                    "cost": t.cost,
                    "cooldown": t.cooldown,
                    "cast": t.cast,
                    "recovery": t.recovery,
                    "damage": t.damage,
                    "reach": t.reach,
                    "move": t.move,
                    "airborne": t.airborne,
                    "uninterruptible": t.uninterruptible,
                    "tell": t.tell,
                }
                for tid, t in techs.items()
            },
            "statuses": {
                sid: {"name": s.name, "desc": s.desc}
                for sid, s in self.world.content.all("statuses").items()
            },
        }
