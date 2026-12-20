"""Loot kit: loot tables and a `Loot` effect that rolls one into a container.

Data:

    [loot_tables.wolf]
    drops = [
      { item = "pelt", chance = 0.8, qty = [1, 1] },
      { item = "fang", chance = 0.3, qty = [1, 2] },
    ]

Use it from any handler or resolver:

    from axis_mundial.kits.loot import Loot
    return [Loot(winner.id, "wolf", container="bag")]

Each drop rolls independently. The effect writes `loot.found` (or
`loot.none`) to the journal unless `journal=False`, and replies nothing.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from ..effects import Effect, EffectError, Give, Journal
from ..events import Event
from ..schema import Definition, Ref
from ..system import System


class Drop(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item: Ref("items")
    chance: float = 1.0
    qty: tuple[int, int] = (1, 1)


class LootTable(Definition):
    """`[loot_tables.<id>]`: independent drops."""

    drops: list[Drop]


def roll(table: LootTable, rng: random.Random) -> dict[str, int]:
    """Roll a table: {item id: quantity} for the drops that hit."""
    out: dict[str, int] = {}
    for d in table.drops:
        if rng.random() < d.chance:
            out[d.item] = out.get(d.item, 0) + rng.randint(*d.qty)
    return out


@dataclass
class Loot(Effect):
    """Roll loot table `table` into `entity`'s `container`."""

    entity: str
    table: str
    container: str = "bag"
    journal: bool = True

    def apply(self, uow) -> list[Event]:
        w = uow.world
        table = w.content.all("loot_tables").get(self.table)
        if table is None:
            raise EffectError("Unknown loot table {table}.", table=self.table)
        got = roll(table, w.rng)
        events: list[Event] = []
        for item, qty in got.items():
            events += Give(self.entity, self.container, item, qty).apply(uow)
        if self.journal:
            if got:
                text = ", ".join(f"{q} {w.item_name(i)}" for i, q in got.items())
                Journal(self.entity, "loot.found", {"loot": text}).apply(uow)
            else:
                Journal(self.entity, "loot.none", {}).apply(uow)
        return events


class LootKit(System):
    """Declares loot tables and their texts. Use the `Loot` effect."""

    name = "loot"
    definitions = {"loot_tables": LootTable}
    texts = {"loot.found": "Loot: {loot}.", "loot.none": "No loot."}
