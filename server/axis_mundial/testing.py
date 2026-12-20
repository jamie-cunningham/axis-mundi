"""Test helpers: a hand-cranked clock, a world factory and a scripted player.

`run_for(world, clock, seconds)` plays time forward the way the app does.

```python
from axis_mundial.testing import FakeClock, Player, make_world

def test_rest():
    clock = FakeClock()
    world = make_world(MY_SYSTEMS, DATA, clock=clock, seed=1)
    ada = Player.join(world, "Ada")
    assert ada.act("rest").ok
    clock.advance(60)
    assert ada.view()["you"]["resources"]["stamina"]["value"] == 30
```
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .entity import Entity
from .store import SqliteStore
from .system import System
from .world import Commit, Result, World


class FakeClock:
    """A clock that only moves when told to."""

    def __init__(self, start: float = 1_000_000.0):
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


def run_for(world: World, clock: FakeClock, seconds: float, step: float = 0.05) -> None:
    """Advance a fake clock in small steps, ticking instances (and the world
    every `tick_seconds`) like the app does."""
    end = clock.t + seconds
    last = clock.t
    while clock.t < end - 1e-9:
        clock.advance(min(step, end - clock.t))
        world.tick_instances()
        if clock.t - last >= world.settings.tick_seconds:
            last = clock.t
            world.tick()


def make_world(
    systems: Iterable[System],
    data_dir: str | Path,
    *,
    clock: FakeClock | None = None,
    seed: int = 0,
    store: Any = None,
) -> World:
    """A world with an in-memory store, a fake clock and a seeded RNG."""
    return World(
        systems,
        data_dir,
        store=store if store is not None else SqliteStore(":memory:"),
        clock=clock or FakeClock(),
        rng=random.Random(seed),
    )


class Player:
    """A connected player you drive from a test, recording what reaches them."""

    def __init__(self, world: World, entity: Entity):
        self.world = world
        self.id = entity.id
        self.messages: list[dict] = []
        world.listen(self._on_commit)

    @classmethod
    def join(cls, world: World, name: str, *, connect: bool = True) -> Player:
        p = cls(world, world.create_character(name))
        if connect:
            world.connect(p.id)
        return p

    def _on_commit(self, c: Commit) -> None:
        self.messages += [m["payload"] for m in c.messages if self.id in m["to"]]

    @property
    def entity(self) -> Entity:
        return self.world.get(self.id)

    def act(self, action: str, target: str | None = None, **args: Any) -> Result:
        return self.world.submit(self.id, action, target, args or None, limit=False)

    def type(self, text: str) -> Result:
        return self.world.submit_text(self.id, text, limit=False)

    def view(self) -> dict:
        return self.world.view(self.id)

    def offers(self, action: str | None = None) -> list[dict]:
        """Affordances in the current view (optionally for one action)."""
        out = self.view()["affordances"]
        return [a for a in out if action is None or a["action"] == action]

    def instance(self) -> dict | None:
        """The instance part of the current view (None when not in one)."""
        return self.world.instance_view(self.id)

    def updates(self, instance_id: str | None = None) -> list[dict]:
        """Instance messages received (optionally for one instance)."""
        return [
            m
            for m in self.messages
            if m.get("type") == "instance" and instance_id in (None, m["id"])
        ]

    def texts(self, kind: str | None = None) -> list[str]:
        """Texts of messages received (optionally of one kind)."""
        return [
            m["text"]
            for m in self.messages
            if m.get("type") == "message" and (kind is None or m.get("kind") == kind)
        ]
