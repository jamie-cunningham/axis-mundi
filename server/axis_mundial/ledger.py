"""Ledgers: conserved quantities that move instead of appearing.

A ledger holds a fixed total of something (power for NPCs, rare spawns, a
world's gold) and records who holds how much of it. Drawing takes from the
free pool and fails when the pool is dry; releasing gives it back; shifting
moves a holding from one holder to another. Nothing is ever created, so a
world built on a ledger is zero-sum by construction.

    [ledgers.npc_power]
    name = "Wild power"
    total = 1000

Holders are any string: an entity id, a group id, a location id. When an
entity is despawned, core releases everything it held (and emits
`ledger.released`), so a slain NPC's power returns to the pool unless a
handler shifted it to the victor first.

What a holding *means* (stats, spawn rights) is the game's rule: read it
with `ctx.held(ledger, holder)` and `ctx.free(ledger)`.

Events: `ledger.drawn`, `ledger.released`, `ledger.shifted`; data has
`ledger`, `holder` (or `from` and `to`) and `amount`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from .effects import Effect, EffectError
from .events import Event
from .schema import Definition
from .system import System, on

if TYPE_CHECKING:
    from .context import Context
    from .world import UnitOfWork


class LedgerDef(Definition):
    """A conserved quantity, from `[ledgers.<id>]`."""

    name: str = ""
    total: float


def _book(uow_or_state: Any, ledger: str) -> dict:
    state = uow_or_state if isinstance(uow_or_state, dict) else uow_or_state.state("ledgers")
    return state.setdefault(ledger, {"held": {}})


def holdings(state: dict, ledger: str) -> dict[str, float]:
    """Who holds how much of a ledger (read-only)."""
    return dict(state.get(ledger, {}).get("held", {}))


def free(world: Any, state: dict, ledger: str) -> float:
    """What is left in a ledger's pool."""
    d = world.content.all("ledgers").get(ledger)
    total = d.total if d else 0.0
    return total - sum(holdings(state, ledger).values())


def _known(uow: UnitOfWork, ledger: str) -> None:
    if ledger not in uow.world.content.all("ledgers"):
        raise EffectError("Unknown ledger {ledger}.", ledger=ledger)


@dataclass
class Draw(Effect):
    """Take `amount` from a ledger's free pool for `holder`. Fails if the pool
    has less, unless `partial` (then takes what there is, maybe nothing)."""

    ledger: str
    holder: str
    amount: float
    partial: bool = False

    def apply(self, uow: UnitOfWork) -> list[Event]:
        _known(uow, self.ledger)
        left = free(uow.world, uow.state("ledgers"), self.ledger)
        amount = self.amount
        if amount > left + 1e-9:
            if not self.partial:
                name = uow.world.content.get("ledgers", self.ledger).name or self.ledger
                raise EffectError("ledger.empty", ledger=name)
            amount = max(0.0, left)
        if amount <= 0:
            return []
        held = _book(uow, self.ledger)["held"]
        held[self.holder] = held.get(self.holder, 0.0) + amount
        uow.touch(self.holder)
        data = {"ledger": self.ledger, "holder": self.holder, "amount": amount}
        return [Event("ledger.drawn", self.holder, data)]


@dataclass
class Release(Effect):
    """Give `amount` (default: all) of a holder's share back to the pool."""

    ledger: str
    holder: str
    amount: float | None = None

    def apply(self, uow: UnitOfWork) -> list[Event]:
        _known(uow, self.ledger)
        held = _book(uow, self.ledger)["held"]
        have = held.get(self.holder, 0.0)
        amount = have if self.amount is None else min(have, self.amount)
        if amount <= 0:
            return []
        rest = have - amount
        if rest > 1e-9:
            held[self.holder] = rest
        else:
            held.pop(self.holder, None)
        uow.touch(self.holder)
        data = {"ledger": self.ledger, "holder": self.holder, "amount": amount}
        return [Event("ledger.released", self.holder, data)]


@dataclass
class Shift(Effect):
    """Move `amount` (default: all) of one holder's share to another."""

    ledger: str
    source: str
    dest: str
    amount: float | None = None

    def apply(self, uow: UnitOfWork) -> list[Event]:
        _known(uow, self.ledger)
        held = _book(uow, self.ledger)["held"]
        have = held.get(self.source, 0.0)
        amount = have if self.amount is None else self.amount
        if amount > have + 1e-9:
            raise EffectError("ledger.short")
        if amount <= 0:
            return []
        rest = have - amount
        if rest > 1e-9:
            held[self.source] = rest
        else:
            held.pop(self.source, None)
        held[self.dest] = held.get(self.dest, 0.0) + amount
        uow.touch(self.source, self.dest)
        data = {"ledger": self.ledger, "from": self.source, "to": self.dest, "amount": amount}
        return [Event("ledger.shifted", self.dest, data)]


class Ledgers(System):
    """Declares ledgers and returns a despawned entity's holdings to the pool."""

    name = "ledgers"
    definitions = {"ledgers": LedgerDef}
    texts = {
        "ledger.empty": "There is no {ledger} left to draw.",
        "ledger.short": "Not enough held to move.",
    }

    @on("entity.despawned")
    def _despawned(self, ctx: Context, ev: Event):
        if not ev.actor:
            return None
        state = ctx.state("ledgers")
        return [
            Release(name, ev.actor)
            for name, book in state.items()
            if ev.actor in book.get("held", {})
        ]
