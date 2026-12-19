"""Real-time beat combat ("beat" mode): the clock around the rules in engine.py.

A `CombatSession` runs one fight as an asyncio task:

    beat_start  -> both sides may press one action
    use         -> ONE PRESS: pressing locks that action in for this beat;
                   the other side now sees its coarse posture (not the action)
    resolve     -> when both have pressed, or the window runs out
                   (no press = pass, or auto-fill if enabled)
    beat_result -> sent to the player, then the next beat starts

The older two-step protocol (`select` then `commit`) is still accepted.

Side 0 is always the player and side 1 the NPC for now, but nothing in
the beat logic depends on that: a `Controller` is either a remote player or
an AI, which is what keeps PvP possible later.
"""

from __future__ import annotations

import asyncio
import random
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from ..content import Content, Enemy
from . import ai
from .engine import Arena, Fighter, available_actions, is_locked, resolve_beat

Send = Callable[[dict], Awaitable[None]]
RESULT_PAUSE = 1.2  # seconds between a beat's result and the next beat


@dataclass
class Side:
    fighter: Fighter
    is_ai: bool
    profile: dict = field(default_factory=dict)  # AI tuning (weights, read, bluff...)
    selection: str | None = None
    committed: bool = False
    auto_fill: bool = False


class CombatSession:
    def __init__(
        self,
        content: Content,
        player: Fighter,
        enemy: Enemy,
        send: Send,
        *,
        auto_fill: bool = False,
        rng: random.Random | None = None,
        beat_seconds: float | None = None,
        result_pause: float = RESULT_PAUSE,
    ):
        self.id = uuid.uuid4().hex[:12]
        self.content = content
        self.enemy = enemy
        self.rng = rng or random.Random()
        self.send = send
        self.window = beat_seconds or enemy.beat_seconds or content.beat.default_seconds
        foe = Fighter(
            name=enemy.name,
            hp=enemy.hp,
            max_hp=enemy.hp,
            energy=round(enemy.energy * content.combat.start_energy_fraction),
            max_energy=enemy.energy,
            power=enemy.power,
            kit=list(enemy.kit),
        )
        self.sides = [
            Side(player, is_ai=False, auto_fill=auto_fill),
            Side(foe, is_ai=True, profile=enemy.ai),
        ]
        self.arena = Arena(range=content.combat.start_range)
        self.beat = 0
        self.log: list[dict] = []
        self.outcome: str | None = None  # "victory" | "defeat" | "fled"
        self._changed = asyncio.Event()
        self._task: asyncio.Task | None = None
        self.deadline = 0.0
        self.result_pause = result_pause

    # ----- views -----------------------------------------------------------
    def posture_of(self, i: int) -> str | None:
        s = self.sides[i]
        if s.fighter.channeling or not s.selection:
            return None
        return self.content.actions[s.selection].posture

    mode = "beat"

    def view(self) -> dict:
        me, foe = self.sides
        return {
            "mode": self.mode,
            "id": self.id,
            "beat": self.beat,
            "range": self.arena.range,
            "window": self.window,
            "deadline_in": max(0.0, self.deadline - time.monotonic()),
            "me": me.fighter.public(self.content),
            "foe": foe.fighter.public(self.content)
            | {"desc": self.enemy.desc, "id": self.enemy.id},
            "foe_posture": self.posture_of(1),
            "selection": me.selection,
            "committed": me.committed,
            "available": available_actions(me.fighter, self.content),
            "locked": is_locked(me.fighter, self.content),
            "auto_fill": me.auto_fill,
        }

    # ----- player input ----------------------------------------------------
    async def select(self, action: str | None, commit: bool = False) -> None:
        me = self.sides[0]
        if me.committed or self.outcome:
            return
        if action is not None and action not in available_actions(me.fighter, self.content):
            return
        me.selection = action
        if commit:
            me.committed = True
        self._changed.set()

    async def use(self, action: str) -> None:
        """One press: lock this action in for the current beat."""
        await self.select(action, commit=True)

    def set_auto_fill(self, on: bool) -> None:
        self.sides[0].auto_fill = on

    # ----- loop ------------------------------------------------------------
    def start(self) -> asyncio.Task:
        self._task = asyncio.create_task(self._run())
        return self._task

    async def wait(self) -> str:
        assert self._task is not None
        await self._task
        return self.outcome or "fled"

    async def _run(self) -> None:
        await self.send({"type": "combat_start", "combat": self.view()})
        while self.outcome is None:
            await self._play_beat()
            await asyncio.sleep(self.result_pause)

    async def _ai_turn(self, i: int, start: float) -> None:
        side, other = self.sides[i], self.sides[1 - i]
        profile = side.profile if side.is_ai else ai.auto_fill_profile(self.content, "beat")
        plan = ai.plan_beat(
            side.fighter,
            other.fighter,
            self.posture_of(1 - i),
            profile,
            self.content,
            self.rng,
            self.arena,
        )
        if plan is None:
            side.committed = True
            self._changed.set()
            return
        # One-press rules: no showing one posture and switching later. Bluffing
        # now means feints, which share a posture with strikes.
        await asyncio.sleep(max(0.0, start + plan.final_at * self.window - time.monotonic()))
        # Decide for real now, reading the opponent's *current* posture.
        final = (
            ai.choose(
                side.fighter,
                other.fighter,
                self.posture_of(1 - i),
                profile,
                self.content,
                self.rng,
                self.arena,
            )
            or plan.final
        )
        side.selection = final
        side.committed = True
        await self._push_posture(i)
        self._changed.set()

    async def _push_posture(self, i: int) -> None:
        if i == 1:  # the player only needs to hear about the foe's posture
            await self.send({"type": "posture", "posture": self.posture_of(1)})

    async def _play_beat(self) -> None:
        self.beat += 1
        start = time.monotonic()
        self.deadline = start + self.window
        for s in self.sides:
            s.selection = None
            s.committed = is_locked(s.fighter, self.content)
        await self.send({"type": "beat_start", "combat": self.view()})

        ai_task = asyncio.create_task(self._ai_turn(1, start))
        try:
            while not all(s.committed for s in self.sides):
                remaining = self.deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._changed.clear()
                try:
                    await asyncio.wait_for(self._changed.wait(), timeout=remaining)
                except TimeoutError:
                    break
        finally:
            if not ai_task.done():
                ai_task.cancel()

        me = self.sides[0]
        if me.selection is None and me.auto_fill and not is_locked(me.fighter, self.content):
            me.selection = ai.choose(
                me.fighter,
                self.sides[1].fighter,
                self.posture_of(1),
                ai.auto_fill_profile(self.content, "beat"),
                self.content,
                self.rng,
                self.arena,
            )

        a, b = self.sides[0].fighter, self.sides[1].fighter
        out_a, out_b = resolve_beat(
            a,
            b,
            self.sides[0].selection,
            self.sides[1].selection,
            self.content,
            self.rng,
            self.arena,
        )
        entry = {
            "beat": self.beat,
            "me": out_a.__dict__,
            "foe": out_b.__dict__,
            "early": time.monotonic() < self.deadline - 0.05,
            "range": self.arena.range,
        }
        self.log.append(entry)

        if out_a.fled:
            self.outcome = "fled"
        elif not a.alive:
            self.outcome = "defeat"
        elif not b.alive:
            self.outcome = "victory"
        await self.send({"type": "beat_result", "result": entry, "combat": self.view()})
