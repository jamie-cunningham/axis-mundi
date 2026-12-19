"""The axis-mundial quickstart: a whole (tiny) game in one file.

Run it from the repository's server/ folder:

    uv run uvicorn --app-dir ../examples/quickstart game:app --reload

then open http://127.0.0.1:8000/docs to try the API.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, Depends

from axis_mundial.app import Deps, create_app
from axis_mundial.character import Character
from axis_mundial.content import load_content
from axis_mundial.game import Game, GameError, Stats
from axis_mundial.store import Store

DATA = Path(__file__).parent / "data"


# 1. Your character: the engine's fields plus your own.
@dataclass
class Hero(Character):
    level: int = 1
    xp: int = 0


# 2. Your rules: a Game subclass. Only stats() is required.
class Quickstart(Game):
    character_cls = Hero

    def stats(self, p: Hero) -> Stats:
        """The progression provider: what a character's level means in a fight."""
        return Stats(
            hp=50 + 10 * p.level,
            energy=30 + 2 * p.level,
            power=1.0 + 0.1 * (p.level - 1),
            title=f"Level {p.level}",
        )

    def new_character(self, name: str) -> Hero:
        p = super().new_character(name)  # full pools, starting kit, start zone
        p.inventory = {"bandage": 2}
        p.note(f"{name} steps into the village.")
        return p

    def tick(self, p: Hero, now: float) -> None:
        """Idle catch-up: energy refills at 1 point a minute, online or not."""
        minutes = max(0.0, (now - p.last_tick) / 60)
        super().tick(p, now)  # sets last_tick, fills an unset pool
        p.energy = min(self.stats(p).energy, p.energy + minutes)

    def on_death(self, p: Hero, summary: dict) -> None:
        """Your death rule, on top of the engine's (lose haul, respawn)."""
        p.xp = 0
        summary["xp_lost"] = True

    def extra_state(self, p: Hero) -> dict:
        return {"level": p.level, "xp": p.xp, "xp_to_level": 10 * p.level}

    # A game-only action, exposed as a route below.
    def train(self, p: Hero) -> dict:
        if not self.content.zones[p.location].extra.get("training"):
            raise GameError("There is nowhere to train here.")
        p.xp += 5
        if p.xp >= 10 * p.level:
            p.xp, p.level = 0, p.level + 1
            p.note(f"You reach level {p.level}!")
        self.save(p)
        return self.state(p)


# 3. Your routes, added to the engine's.
def routes(router: APIRouter, deps: Deps) -> None:
    @router.post("/api/train")
    def train(p: Hero = Depends(deps.player), game: Quickstart = Depends(deps.game)):
        return game.train(p)


def make_game() -> Quickstart:
    return Quickstart(load_content(DATA), Store(os.environ.get("QUICKSTART_DB", "quickstart.db"), Hero))


app = create_app(make_game, title="Quickstart", extend=routes)
