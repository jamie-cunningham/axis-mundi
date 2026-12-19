"""Pure rules for tick-queued global-cooldown combat ("gcd" mode).

No clocks, no networking, no randomness of its own (flee rolls use the rng
you pass in). `rt_session.py` drives `Fight.step()` on a timer and feeds it
presses; tests drive it directly.

One press, one action
  A press is queued on the fighter. On the next tick, if the fighter is free
  (not recovering, not casting, not staggered) and the action is usable, it
  starts. A press made while busy waits up to `buffer_seconds`, so mashing
  slightly early still feels responsive; the newest press replaces older ones.

Time is counted in whole ticks. All durations in the data are seconds and are
rounded up to ticks by `GcdRules.ticks()`.

Resolution order inside one tick
  1. Expire statuses and defense windows that ended.
  2. Start queued actions: pay energy, set recovery and cooldown, open defense /
     airborne windows, begin casts (with a cast bar the opponent can read).
     Instant actions fire now.
  3. Casts whose bar has filled release (fire) now.
  4. Movement from everything that fired. Opposite moves cancel.
  5. Hits from everything that fired, against the defender's open window:
     reach, defense multipliers, Exposed, power ratio, mastery, damage scale.
     Reactions: parry staggers (`on_defend`), interrupting hits break casts,
     any hit breaks a `fragile` cast, stagger breaks casts.
  6. Feints that release check `baits` against the opponent's open window.
  7. Energy regeneration and gains, flee rolls.

Everything that happened is returned as a list of events for presentation.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from ..content import Action, Content
from .engine import Arena, mastery_mult


@dataclass
class Cast:
    action: str  # what is really being cast
    shown: str  # what the opponent sees (differs for feints)
    started: int
    release: int  # tick on which it fires


@dataclass
class RtFighter:
    """One side of a gcd fight. Players and NPCs use the same structure."""

    name: str
    hp: int
    max_hp: int
    energy: float
    max_energy: int
    power: float
    kit: list[str]
    mastery: dict[str, int] = field(default_factory=dict)
    can_flee: bool = False
    ready_at: int = 0  # first tick the fighter may start a new action
    recovery_total: int = 0  # length of the current recovery, for the UI sweep
    cooldowns: dict[str, int] = field(default_factory=dict)  # action -> ready tick
    cast: Cast | None = None
    defending: str | None = None  # action whose defense window is open
    defend_until: int = -1  # last tick (inclusive) of that window
    airborne_until: int = -1
    statuses: dict[str, int] = field(default_factory=dict)  # status -> expiry tick
    queued: str | None = None
    queued_at: int = 0

    @property
    def alive(self) -> bool:
        return self.hp > 0

    def airborne(self, now: int) -> bool:
        return now <= self.airborne_until

    def staggered(self, content: Content) -> bool:
        return any(content.statuses[s].forced_pass for s in self.statuses)

    def busy(self, now: int, content: Content) -> bool:
        return self.cast is not None or now < self.ready_at or self.staggered(content)

    def usable(self, aid: str, now: int, content: Content) -> bool:
        """Could this action start right now (ignoring being busy)?"""
        if aid not in self.kit:
            return False
        act = content.actions[aid]
        if act.flee_chance and not self.can_flee:
            return False
        return self.energy >= act.cost and self.cooldowns.get(aid, 0) <= now

    def public(self, now: int, content: Content, *, own: bool) -> dict:
        """What the UI shows. `own` adds private timers (cooldowns, recovery)."""
        t = content.gcd.tick_seconds
        cast = None
        if self.cast:
            shown = content.actions[self.cast.shown if not own else self.cast.action]
            cast = {
                "action": shown.id,
                "name": shown.name,
                "tell": shown.tell,
                "total": (self.cast.release - self.cast.started) * t,
                "left": max(0, self.cast.release - now) * t,
                "uninterruptible": shown.uninterruptible,
            }
        out = {
            "name": self.name,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "energy": int(self.energy),
            "max_energy": self.max_energy,
            "statuses": {s: max(0, end - now) * t for s, end in self.statuses.items()},
            "cast": cast,
            "defending": self.defending if now <= self.defend_until else None,
            "airborne": self.airborne(now),
        }
        if own:
            out["ready_in"] = max(0, self.ready_at - now) * t
            out["recovery"] = self.recovery_total * t
            out["cooldowns"] = {
                a: (end - now) * t for a, end in self.cooldowns.items() if end > now
            }
            out["queued"] = self.queued
        return out


class Fight:
    """Two fighters, a shared range band, and a tick counter."""

    def __init__(
        self,
        a: RtFighter,
        b: RtFighter,
        content: Content,
        rng: random.Random | None = None,
        arena: Arena | None = None,
    ):
        self.f = (a, b)
        self.content = content
        self.rules = content.gcd
        self.rng = rng or random.Random()
        self.arena = arena or Arena(range=content.combat.start_range)
        self.now = 0

    # ----- input -----------------------------------------------------------
    def press(self, i: int, aid: str) -> bool:
        """Queue an action for side i. False if it isn't in their kit."""
        f = self.f[i]
        if aid not in f.kit:
            return False
        f.queued = aid
        f.queued_at = self.now
        return True

    def ticks(self, seconds: float) -> int:
        return self.rules.ticks(seconds)

    def recovery_of(self, act: Action) -> int:
        rec = self.rules.default_recovery if act.recovery is None else act.recovery
        return self.ticks(rec)

    # ----- one tick ----------------------------------------------------------
    def step(self) -> list[dict]:
        now = self.now
        c = self.content
        ev: list[dict] = []
        firing: list[tuple[int, Action]] = []

        # 1. Expiry.
        for f in self.f:
            f.statuses = {s: end for s, end in f.statuses.items() if end > now}
            if f.defend_until < now:
                f.defending = None

        # 2. Starts.
        for i, f in enumerate(self.f):
            if f.queued is None:
                continue
            if now - f.queued_at > self.ticks(self.rules.buffer_seconds):
                f.queued = None  # stale press
                continue
            if f.busy(now, c):
                continue
            aid, f.queued = f.queued, None
            if not f.usable(aid, now, c):
                ev.append({"who": i, "type": "fizzle", "action": aid})
                continue
            act = c.actions[aid]
            f.energy -= act.cost
            f.mastery[aid] = f.mastery.get(aid, 0) + 1
            cast = self.ticks(act.cast)
            rec = self.recovery_of(act)
            f.ready_at = now + cast + rec
            f.recovery_total = cast + rec
            if act.cooldown:
                f.cooldowns[aid] = now + self.ticks(act.cooldown)
            if act.active:
                f.defending = aid if act.defense or act.kind in ("guard", "evade") else None
                f.defend_until = now + self.ticks(act.active) - 1
                if act.airborne:
                    f.airborne_until = f.defend_until
            if cast:
                f.cast = Cast(aid, act.disguise or aid, now, now + cast)
                ev.append({"who": i, "type": "cast", "action": aid, "shown": f.cast.shown})
            else:
                ev.append({"who": i, "type": "use", "action": aid})
                firing.append((i, act))

        # 3. Releases.
        for i, f in enumerate(self.f):
            if f.cast and f.cast.release == now:
                act = c.actions[f.cast.action]
                f.cast = None
                ev.append({"who": i, "type": "release", "action": act.id})
                firing.append((i, act))

        # 4. Movement.
        moves = {act.move for _, act in firing if act.move}
        if len(moves) == 1:
            new = moves.pop()
            if new != self.arena.range:
                self.arena.range = new
                ev.append({"who": None, "type": "range", "range": new})

        # 5. Hits.
        new_status: list[dict[str, int]] = [{}, {}]
        for i, act in firing:
            if not act.damage:
                continue
            j = 1 - i
            att, dfd = self.f[i], self.f[j]
            if self.arena.range not in act.reach:
                ev.append({"who": i, "type": "miss", "action": act.id, "reason": "range"})
                continue
            mult = 1.0
            def_act = c.actions[dfd.defending] if dfd.defending else None
            if def_act is not None:
                mult *= def_act.defense.get(act.kind, 1.0)
            for s in dfd.statuses:
                mult *= c.statuses[s].damage_taken_mult
            dmg = act.damage * self.rules.damage_scale * mult * att.power / dfd.power
            dmg *= mastery_mult(att.mastery.get(act.id, 0))
            dmg = max(0, round(dmg))
            if mult == 0:
                ev.append({"who": j, "type": "evade", "action": def_act.id, "from": act.id})
            dfd.hp -= dmg
            if dmg or mult:
                ev.append({"who": i, "type": "hit", "action": act.id, "damage": dmg})
            if def_act is not None and act.kind in def_act.on_defend:
                status = def_act.on_defend[act.kind]
                new_status[i][status] = c.statuses[status].seconds
                ev.append({"who": j, "type": "parry", "action": def_act.id, "status": status})
            if dfd.cast and dmg > 0:
                casting = c.actions[dfd.cast.action]
                if not casting.uninterruptible and (act.interrupts or casting.fragile):
                    ev.append({"who": j, "type": "interrupted", "action": casting.id})
                    dfd.cast = None
                    dfd.ready_at = now + self.ticks(self.rules.default_recovery)
                    dfd.recovery_total = self.ticks(self.rules.default_recovery)

        # 6. Feints and other baits, checked as the bait fires.
        for i, act in firing:
            if not act.baits:
                continue
            j = 1 - i
            dfd = self.f[j]
            their = c.actions[dfd.defending] if dfd.defending else None
            status = act.baits.get(their.kind) if their else None
            if status:
                new_status[j][status] = c.statuses[status].seconds
                ev.append({"who": i, "type": "baited", "action": act.id, "status": status})
            elif act.kind == "feint":
                ev.append({"who": i, "type": "feint", "action": act.id})

        # Apply statuses; stagger breaks casts.
        for i, f in enumerate(self.f):
            for s, secs in new_status[i].items():
                f.statuses[s] = now + 1 + self.ticks(secs)
                if c.statuses[s].forced_pass and f.cast:
                    casting = c.actions[f.cast.action]
                    if not casting.uninterruptible:
                        ev.append({"who": i, "type": "interrupted", "action": casting.id})
                        f.cast = None

        # 7. Energy, flee.
        for i, f in enumerate(self.f):
            f.energy += self.rules.energy_regen * self.rules.tick_seconds
            for k, act in firing:
                if k != i:
                    continue
                f.energy += act.gain
                if act.flee_chance and self.rng.random() < act.flee_chance:
                    ev.append({"who": i, "type": "fled"})
                elif act.flee_chance:
                    ev.append({"who": i, "type": "flee_failed"})
            f.energy = max(0.0, min(float(f.max_energy), f.energy))
            f.hp = max(0, f.hp)

        for e in ev:
            e["t"] = now
        self.now += 1
        return ev
