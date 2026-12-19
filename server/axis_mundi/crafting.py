"""Crafting: combine ingredients, then manage the heat (a push-your-luck minigame).

Works for any heat-driven craft: alchemy at a furnace, smithing at a forge,
cooking at a hearth. The server owns the batch; the client only sends
raise / hold / lower choices, so the result can't be faked. Tuning lives in
the game's crafting.toml.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .content import Content, Recipe

MOVES = ("raise", "hold", "lower")
UNKNOWN_BAND = (40, 60)


def match_recipe(content: Content, ingredients: dict[str, int]) -> Recipe | None:
    wanted = {k: v for k, v in ingredients.items() if v > 0}
    for r in content.recipes.values():
        if r.ingredients == wanted:
            return r
    return None


@dataclass
class Batch:
    recipe: Recipe | None
    ingredients: dict[str, int]
    heat: int
    steps: int
    step: int = 0
    good: int = 0
    pending_drift: int = 0
    history: list[dict] = field(default_factory=list)

    @property
    def done(self) -> bool:
        return self.step >= self.steps

    def public(self) -> dict:
        band = self.recipe.band if self.recipe else UNKNOWN_BAND
        return {
            "heat": self.heat,
            "band": list(band),
            "step": self.step,
            "steps": self.steps,
            "good": self.good,
            "drift": self.pending_drift,
            "history": self.history,
            "done": self.done,
        }


def start(content: Content, ingredients: dict[str, int], rng: random.Random) -> Batch:
    recipe = match_recipe(content, ingredients)
    rules = content.crafting
    # Unknown mixtures still burn for a few turns; they just always fail.
    b = Batch(
        recipe=recipe,
        ingredients=ingredients,
        heat=rules.start_heat,
        steps=recipe.steps if recipe else rules.fail_steps,
    )
    b.pending_drift = rng.randint(*rules.drift)
    return b


def tend(content: Content, b: Batch, move: str, rng: random.Random) -> None:
    """Apply this turn's drift (already shown to the player) and their move."""
    if b.done:
        raise ValueError("batch finished")
    if move not in MOVES:
        raise ValueError(f"move must be one of {MOVES}")
    rules = content.crafting
    delta = {"raise": rules.raise_, "hold": 0, "lower": rules.lower}[move]
    b.heat = max(0, min(100, b.heat + b.pending_drift + delta))
    lo, hi = b.recipe.band if b.recipe else UNKNOWN_BAND
    ok = lo <= b.heat <= hi
    b.good += int(ok)
    b.history.append({"move": move, "drift": b.pending_drift, "heat": b.heat, "ok": ok})
    b.step += 1
    b.pending_drift = rng.randint(*rules.drift)


def result(content: Content, b: Batch) -> tuple[str, int] | None:
    """(item id, quantity) produced by a finished batch; None if it yields nothing."""
    qty = b.recipe.yields[b.good] if b.recipe else 0
    if qty > 0:
        return b.recipe.output, qty
    fail = content.crafting.fail_item
    return (fail, 1) if fail else None
