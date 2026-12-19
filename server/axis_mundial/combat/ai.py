"""NPC decision making for beat combat.

An AI controller plays by exactly the same rules as a player: it picks an
action during the beat window, may change its pick (bluffing with posture),
and only its last pick counts. It reads the opponent's *posture* and *tell*,
never their hidden selection.

The same policy, with weaker settings, is used for a player's optional
auto-fill (see `auto_fill_profile`).
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from ..content import Content
from .engine import Arena, Fighter, available_actions

# Weak, honest policy used when a player turns on auto-fill. A game tunes it
# per mode in combat.toml: [auto_fill.gcd] / [auto_fill.beat].
DEFAULT_AUTO_FILL = {
    "beat": {"read": 0.25, "bluff": 0.0, "commit": [0.5, 0.9]},
    "gcd": {"read": 0.25, "react": [2, 3], "pace": 0.6, "bluff": 0.0},
}


def auto_fill_profile(content: Content, mode: str) -> dict:
    return DEFAULT_AUTO_FILL[mode] | content.auto_fill.get(mode, {})


@dataclass
class Plan:
    """What the AI will do this beat: an optional opening pick shown for its
    posture, a final pick, and when (as a fraction of the window) to make each."""

    opening: str | None
    opening_at: float
    final: str
    final_at: float


def _weighted(rng: random.Random, weights: dict[str, float]) -> str | None:
    items = [(k, w) for k, w in weights.items() if w > 0]
    if not items:
        return None
    total = sum(w for _, w in items)
    r = rng.uniform(0, total)
    for k, w in items:
        r -= w
        if r <= 0:
            return k
    return items[-1][0]


def _showing(posture: str | None, content: Content) -> list:
    """Actions whose posture matches what the opponent is showing. Postures are
    data, so the AI reasons about the kinds of action behind them, not the text."""
    if not posture:
        return []
    return [a for a in content.actions.values() if a.posture == posture]


def choose(
    me: Fighter,
    them: Fighter,
    their_posture: str | None,
    profile: dict,
    content: Content,
    rng: random.Random,
    arena: Arena | None = None,
) -> str | None:
    """Pick one action given what is visible about the opponent and the field."""
    options = available_actions(me, content)
    if not options:
        return None
    base = profile.get("weights", {})
    w = {a: float(base.get(a, 0.5)) for a in options}

    def boost(kind: str, factor: float) -> None:
        for a in options:
            if content.actions[a].kind == kind:
                w[a] *= factor

    # Never flee as an NPC; the player-side auto-fill doesn't flee either.
    for a in options:
        if content.actions[a].flee_chance:
            w[a] = 0

    # Range: attacks that can't reach are unlikely (the foe might still step in).
    rng_band = arena.range if arena else "near"
    for a in options:
        act = content.actions[a]
        if (act.kind == "strike" or act.is_technique) and rng_band not in act.reach:
            w[a] *= 0.15
        if act.move == rng_band:
            w[a] = 0  # already there
        elif act.move == "near":
            w[a] *= 4.0
    showing = _showing(their_posture, content)
    kinds = {a.kind for a in showing}
    if rng_band == "near" and any(a.move == "far" for a in showing):
        boost("technique", 2.0)

    # Bluffers like feints (one-press: you can't show one posture then switch).
    boost("feint", 1 + 3 * profile.get("bluff", 0.0))

    # Low energy: lean toward recovering.
    if me.energy < me.max_energy * 0.25:
        boost("recover", 3.0)

    if rng.random() < profile.get("read", 0.0):
        tell = them.channeling
        if tell:
            # Honest tell: interrupt while they channel, dodge the release.
            if them.channel_left > 0:  # still winding up next beat
                boost("strike", 4.0)
            else:
                boost("evade", 6.0)
                boost("strike", 1.5)  # trading is also an answer
            boost("guard", 0.2)
        elif "guard" in kinds:
            boost("technique", 3.0)
            boost("feint", 3.0)
            boost("strike", 0.4)
        elif kinds & {"strike", "feint"}:
            boost("guard", 3.0)
        elif kinds & {"technique", "recover"}:
            boost("strike", 3.0)
        elif "evade" in kinds:
            boost("strike", 2.5)
            boost("technique", 0.3)
    return _weighted(rng, w)


def plan_beat(
    me: Fighter,
    them: Fighter,
    their_posture: str | None,
    profile: dict,
    content: Content,
    rng: random.Random,
    arena: Arena | None = None,
) -> Plan | None:
    """Plan an opening and final pick for this beat (None if locked)."""
    final = choose(me, them, their_posture, profile, content, rng, arena)
    if final is None:
        return None
    lo, hi = profile.get("commit", [0.3, 0.8])
    final_at = rng.uniform(lo, hi)
    opening = None
    opening_at = 0.0
    if rng.random() < profile.get("bluff", 0.0):
        # Show a different posture first, then switch late.
        final_post = content.actions[final].posture
        decoys = [
            a
            for a in available_actions(me, content)
            if content.actions[a].posture != final_post and not content.actions[a].flee_chance
        ]
        if decoys:
            opening = rng.choice(decoys)
            opening_at = rng.uniform(0.05, max(0.1, lo))
            final_at = max(final_at, 0.75)
    return Plan(opening=opening, opening_at=opening_at, final=final, final_at=final_at)


# ----- gcd mode ----------------------------------------------------------------


class RtBrain:
    """NPC (or auto-fill) controller for gcd combat.

    It sees exactly what a player sees: the opponent's cast bar (which can be a
    feint's disguise), range, statuses and its own timers. Reactions are
    deliberately human: each cast is read with probability `read`, and the
    response lands `react` ticks later (a range), so a well-timed player feint
    or a fast cast can beat it.

    Profile fields (enemy `ai` table in world.toml, or [auto_fill.gcd]):
      weights   base preference per action when choosing freely
      read      chance to recognise and answer a cast bar
      react     [lo, hi] reaction delay in ticks
      pace      chance per free tick to start something (lower = more patient)
      bluff     extra weight on feints
    """

    def __init__(self, profile: dict, content: Content, rng: random.Random):
        self.p = profile
        self.c = content
        self.rng = rng
        self.read_cast: tuple[int, int] | None = None  # (opponent cast start, tick to act)
        self.answer: str | None = None

    def _usable(self, me, now: int) -> list[str]:
        return [
            a for a in me.kit if me.usable(a, now, self.c) and not self.c.actions[a].flee_chance
        ]

    def _plan_answer(self, me, them, now: int, rng_band: str) -> str | None:
        """Pick an answer to the opponent's visible cast, or None."""
        cast = them.cast
        shown = self.c.actions[cast.shown]
        left = cast.release - now
        opts = self._usable(me, now)

        def find(pred):
            hits = [a for a in opts if pred(self.c.actions[a])]
            return self.rng.choice(hits) if hits else None

        # Interrupt if it can be interrupted and we can reach in time.
        if not shown.uninterruptible and left >= 1:
            strike = find(
                lambda a: a.interrupts and a.damage and rng_band in a.reach and not a.cast
            )
            if strike is None:
                strike = find(lambda a: a.interrupts and a.damage and a.move == "near")
            if strike and self.rng.random() < 0.6:
                return strike
        # Otherwise defend: dodge or parry, whichever reduces this kind most.
        best, best_mult = None, 1.0
        for a in opts:
            act = self.c.actions[a]
            if not act.active:
                continue
            m = act.defense.get(shown.kind, 1.0)
            if act.move == "far" and rng_band == "near" and "far" not in shown.reach:
                m = 0.0
            if m < best_mult:
                best, best_mult = a, m
        return best

    def decide(self, me, them, now: int, rng_band: str) -> str | None:
        """Called every tick while `me` is free. Returns an action to press."""
        # Read a new cast bar once.
        if them.cast and (self.read_cast is None or self.read_cast[0] != them.cast.started):
            act_at = now + self.rng.randint(*self.p.get("react", [1, 2]))
            self.read_cast = (them.cast.started, act_at)
            self.answer = None
            if self.rng.random() < self.p.get("read", 0.3):
                self.answer = self._plan_answer(me, them, act_at, rng_band) or None
        if them.cast and self.answer and self.read_cast:
            act = self.c.actions[self.answer]
            _, act_at = self.read_cast
            if act.active:
                # Time the window so it covers the release tick.
                window = self.c.gcd.ticks(act.active)
                act_at = max(act_at, them.cast.release - window + 1)
            if now >= act_at:
                answer, self.answer = self.answer, None
                return answer
            return None  # wait for the right moment
        if self.rng.random() > self.p.get("pace", 0.5):
            return None
        opts = self._usable(me, now)
        if not opts:
            return None
        base = self.p.get("weights", {})
        w = {a: float(base.get(a, 0.5)) for a in opts}
        for a in opts:
            act = self.c.actions[a]
            if act.damage and rng_band not in act.reach and act.move != "near":
                w[a] *= 0.1
            if act.move and act.move == rng_band:
                w[a] *= 0.05 if not act.damage else 1.0
            if act.move == "near" and rng_band == "far":
                w[a] *= 4.0
            if act.kind in ("guard", "evade") and not them.cast:
                w[a] *= 0.3  # defending at nothing wastes tempo
            if act.kind == "feint":
                w[a] *= 1 + 3 * self.p.get("bluff", 0.0)
            if act.gain and me.energy < me.max_energy * 0.3:
                w[a] *= 3.0
        return _weighted(self.rng, w)
