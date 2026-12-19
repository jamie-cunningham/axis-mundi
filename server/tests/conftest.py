import random
from dataclasses import dataclass
from pathlib import Path

import pytest

from axis_mundial.character import Character
from axis_mundial.content import load_content
from axis_mundial.game import Game, Stats
from axis_mundial.store import Store

DATA = Path(__file__).parent / "data"
C = load_content(DATA)


@dataclass
class Hero(Character):
    """A minimal game character: one extra persistent field."""

    level: int = 1


class TestGame(Game):
    """The smallest possible game on the engine: flat stats per level."""

    __test__ = False
    character_cls = Hero

    def stats(self, p: Hero) -> Stats:
        return Stats(hp=60 + 10 * p.level, energy=40, power=1.0, title=f"Level {p.level}")

    def new_character(self, name: str) -> Hero:
        p = super().new_character(name)
        p.inventory = {"potion": 2}
        p.note(f"{name} arrives in the square.")
        return p


class Clock:
    """A hand-cranked clock so idle catch-up is exact in tests."""

    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t

    def minutes(self, m: float) -> None:
        self.t += 60 * m


@pytest.fixture
def content():
    return C


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def game(clock):
    return TestGame(
        C,
        Store(":memory:", Hero),
        clock=clock,
        rng=random.Random(1),
        beat_seconds=0.05,
        tick_seconds=0.002,
    )
