"""The persistent character record: what every game's player has.

A game subclasses `Character` (a dataclass) to add its own fields, such as a
progression track. Saves from older builds load safely: unknown keys are
dropped by `from_dict`, and a game can override `migrate` to rename old keys.

Two combat pools are engine-level: `hp` and `energy` (each game names energy:
qi, mana, stamina...). Their maximums come from the game's progression
provider (`Game.stats`). `energy = -1` means "not set yet": the game fills it on
the first tick.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import asdict, dataclass, field
from typing import Self


@dataclass
class Character:
    id: str
    name: str
    token: str
    hp: float = 0
    energy: float = -1
    location: str = ""
    inventory: dict[str, int] = field(default_factory=dict)  # banked items (safe)
    haul: dict[str, int] = field(default_factory=dict)  # carried, lost on wild death
    mastery: dict[str, int] = field(default_factory=dict)  # action id -> uses
    kit: list[str] = field(default_factory=list)
    last_tick: float = 0.0
    auto_fill: bool = False
    combat_mode: str = ""  # "" = the game's default; "gcd" | "beat"
    log: list[str] = field(default_factory=list)  # recent personal journal lines
    log_count: int = 0  # total lines ever written, so clients can spot new ones

    @classmethod
    def create(cls, name: str, **fields) -> Self:
        return cls(id=uuid.uuid4().hex, name=name, token=secrets.token_urlsafe(24), **fields)

    # ----- persistence -----------------------------------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def migrate(cls, d: dict) -> dict:
        """Rename keys from older saves. Override in a game (call super)."""
        return d

    @classmethod
    def from_dict(cls, d: dict) -> Self:
        d = cls.migrate(dict(d))
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    # ----- journal ---------------------------------------------------------
    def note(self, text: str) -> None:
        self.log.append(text)
        self.log_count += 1
        del self.log[:-30]

    # ----- items -----------------------------------------------------------
    def add(self, bag: dict[str, int], item: str, qty: int) -> None:
        bag[item] = bag.get(item, 0) + qty
        if bag[item] <= 0:
            del bag[item]

    def bank_haul(self) -> dict[str, int]:
        banked = dict(self.haul)
        for item, qty in self.haul.items():
            self.add(self.inventory, item, qty)
        self.haul.clear()
        return banked

    def count(self, item: str) -> int:
        """Items usable right now: banked plus carried."""
        return self.inventory.get(item, 0) + self.haul.get(item, 0)

    def take(self, item: str, qty: int) -> bool:
        """Remove items, spending carried haul first. False if not enough."""
        if self.count(item) < qty:
            return False
        from_haul = min(qty, self.haul.get(item, 0))
        if from_haul:
            self.add(self.haul, item, -from_haul)
        if qty - from_haul:
            self.add(self.inventory, item, -(qty - from_haul))
        return True
