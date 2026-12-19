"""Tick-queued GCD combat ("gcd" mode): the clock around realtime.py.

    combat_start -> sent once
    use          -> ONE PRESS: queued, fires on the next tick if free
    combat_tick  -> after every tick: events + the full view
    combat_end   -> sent by the game service

Side 0 is the player, side 1 the NPC, but the tick logic doesn't care which
side is controlled by whom, which keeps PvP open.
"""

from __future__ import annotations

import asyncio
import random
import uuid
from collections.abc import Awaitable, Callable

from ..content import Content, Enemy
from . import ai
from .realtime import Fight, RtFighter

Send = Callable[[dict], Awaitable[None]]


class _Side:
    def __init__(self, fighter: RtFighter, brain: ai.RtBrain | None):
        self.fighter = fighter
        self.brain = brain
        self.auto_fill = False


class RtCombatSession:
    mode = "gcd"

    def __init__(
        self,
        content: Content,
        player: RtFighter,
        enemy: Enemy,
        send: Send,
        *,
        auto_fill: bool = False,
        rng: random.Random | None = None,
        tick_seconds: float | None = None,  # wall-clock override for tests
    ):
        self.id = uuid.uuid4().hex[:12]
        self.content = content
        self.enemy = enemy
        self.rng = rng or random.Random()
        self.send = send
        self.wall_tick = tick_seconds if tick_seconds is not None else content.gcd.tick_seconds
        foe = RtFighter(
            name=enemy.name,
            hp=enemy.hp,
            max_hp=enemy.hp,
            energy=round(enemy.energy * content.combat.start_energy_fraction),
            max_energy=enemy.energy,
            power=enemy.power,
            kit=list(enemy.kit),
        )
        self.sides = [
            _Side(player, ai.RtBrain(ai.auto_fill_profile(content, "gcd"), content, self.rng)),
            _Side(foe, ai.RtBrain(enemy.ai, content, self.rng)),
        ]
        self.sides[0].auto_fill = auto_fill
        self.fight = Fight(player, foe, content, self.rng)
        self.log: list[dict] = []
        self.outcome: str | None = None
        self._task: asyncio.Task | None = None

    # ----- views -----------------------------------------------------------
    def _events_for_player(self, events: list[dict]) -> list[dict]:
        out = []
        for e in events:
            e = dict(e)
            who = e.pop("who")
            e["side"] = None if who is None else ("me" if who == 0 else "foe")
            # Never leak what a feint really is while it is still casting.
            if who == 1 and e["type"] == "cast":
                e["action"] = e["shown"]
            e.pop("shown", None)
            out.append(e)
        return out

    def view(self) -> dict:
        f, c = self.fight, self.content
        me, foe = self.sides
        return {
            "mode": self.mode,
            "id": self.id,
            "tick": f.now,
            "tick_seconds": c.gcd.tick_seconds,
            "range": f.arena.range,
            "me": me.fighter.public(f.now, c, own=True),
            "foe": foe.fighter.public(f.now, c, own=False)
            | {"desc": self.enemy.desc, "id": self.enemy.id},
            "available": [a for a in me.fighter.kit if me.fighter.usable(a, f.now, c)],
            "locked": me.fighter.busy(f.now, c),
            "auto_fill": me.auto_fill,
        }

    # ----- player input ----------------------------------------------------
    async def use(self, action: str) -> None:
        if self.outcome:
            return
        self.fight.press(0, action)

    async def select(self, action: str | None, commit: bool = False) -> None:
        """Old two-step protocol: any select is a press in gcd mode."""
        if action:
            await self.use(action)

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

    def think(self) -> None:
        """Let AI-controlled sides queue a press for this tick."""
        f = self.fight
        for i, side in enumerate(self.sides):
            me, them = side.fighter, self.sides[1 - i].fighter
            if i == 0 and (not side.auto_fill or me.queued):
                continue
            if me.busy(f.now, self.content) or me.queued:
                continue
            pick = side.brain.decide(me, them, f.now, f.arena.range)
            if pick:
                f.press(i, pick)

    def tick(self) -> list[dict]:
        """Advance one tick (no sleeping). Returns player-facing events."""
        self.think()
        events = self.fight.step()
        a, b = self.sides[0].fighter, self.sides[1].fighter
        if any(e["type"] == "fled" and e["who"] == 0 for e in events):
            self.outcome = "fled"
        elif not a.alive:
            self.outcome = "defeat"
        elif not b.alive:
            self.outcome = "victory"
        out = self._events_for_player(events)
        self.log.extend(out)
        return out

    async def _run(self) -> None:
        await self.send({"type": "combat_start", "combat": self.view()})
        loop = asyncio.get_running_loop()
        next_at = loop.time()
        while self.outcome is None:
            next_at += self.wall_tick
            await asyncio.sleep(max(0.0, next_at - loop.time()))
            events = self.tick()
            # Every tick: cast bars and cooldown sweeps move each tick anyway,
            # and the payload is small (2 messages a second at 0.5s ticks).
            await self.send({"type": "combat_tick", "events": events, "combat": self.view()})
