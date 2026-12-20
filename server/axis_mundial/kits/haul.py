"""Haul kit: what you carry is banked somewhere safe, and lost on a bad day.

Data:

    [settings.haul]
    carry = "haul"           # container for what you pick up out there
    bank = "bank"            # container that is safe
    safe_tag = "safe"        # location tag where the haul is banked
    lose_on = "entity.died"  # event (actor = the entity) that empties the haul

Put both containers in `[settings.world] containers`. Point gathering and loot
at the `carry` container. Spend items with `ctx.take(...)` and no container
list to use haul first, then bank, in the order the containers are listed.
"""

from __future__ import annotations

from ..context import Context
from ..events import Event
from ..schema import Settings
from ..system import System, on


class HaulSettings(Settings):
    """`[settings.haul]`."""

    carry: str = "haul"
    bank: str = "bank"
    safe_tag: str = "safe"
    lose_on: str = "entity.died"


class Haul(System):
    """Banks the carry container on entering a safe place; empties it on `lose_on`."""

    name = "haul"
    settings = HaulSettings
    texts = {
        "haul.banked": "You stow your haul: {items}.",
        "haul.lost": "Your haul is lost: {items}.",
    }

    def setup(self) -> None:
        # First in line: a death handler that moves the entity somewhere safe
        # must not bank the haul before it is lost.
        self.world.handlers[self.config.lose_on].insert(0, self._lose)

    def _fmt(self, bag: dict[str, int]) -> str:
        return ", ".join(f"{q} {self.world.item_name(i)}" for i, q in bag.items())

    @on("entity.moved")
    def _bank(self, ctx: Context, ev: Event):
        e, cfg = ctx.actor, self.config
        if e is None or not ctx.loc(ev.data["to"]).tags.get(cfg.safe_tag):
            return None
        carried = dict(e.containers.get(cfg.carry, {}))
        if not carried:
            return None
        return [
            ctx.transfer(e, cfg.carry, e, cfg.bank),
            ctx.journal(e, "haul.banked", items=self._fmt(carried)),
        ]

    def _lose(self, ctx: Context, ev: Event):
        e = ctx.actor
        if e is None:
            return None
        carried = dict(e.containers.get(self.config.carry, {}))
        if not carried:
            return None
        ctx.reply(lost=carried)
        return [
            *(ctx.give(e, self.config.carry, i, -q) for i, q in carried.items()),
            ctx.journal(e, "haul.lost", items=self._fmt(carried)),
        ]
