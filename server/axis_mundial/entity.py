"""Entities and locations: the things in the world and the places they stand.

An `Entity` is anything that acts or is acted on: a player character, an
NPC, a unique item. What it *is* lives in its components, resources and
containers, all defined by the game's systems. A `Location` is a scene node
from the game's `locations` definitions plus mutable state components.

Systems never mutate these directly. They return effects, and the world's
action pipeline applies them (see `axis_mundial.effects`).
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass, field
from typing import TypeVar

from .schema import Component, Definition

C = TypeVar("C", bound=Component)


@dataclass
class Entity:
    """A thing in the world. Players have a `token`; NPCs don't."""

    id: str
    kind: str
    name: str
    location: str = ""
    token: str | None = None
    last_tick: float = 0.0
    components: dict[str, Component] = field(default_factory=dict)
    resources: dict[str, float] = field(default_factory=dict)  # current values
    containers: dict[str, dict[str, int]] = field(default_factory=dict)  # item stacks
    journal: list[str] = field(default_factory=list)
    journal_count: int = 0
    unknown: dict[str, dict] = field(default_factory=dict)  # components no system declares

    @classmethod
    def new(cls, kind: str, name: str, *, player: bool = False, **fields) -> Entity:
        """A fresh entity with a random id (and a login token for players)."""
        token = secrets.token_urlsafe(24) if player else None
        return cls(id=uuid.uuid4().hex, kind=kind, name=name, token=token, **fields)

    @property
    def is_player(self) -> bool:
        return self.token is not None

    def get(self, cls: type[C]) -> C | None:
        """This entity's component of type `cls`, or None."""
        c = self.components.get(cls.key)
        return c if isinstance(c, cls) else None

    def require(self, cls: type[C]) -> C:
        """Like `get`, but raises `KeyError` if the component is missing."""
        c = self.get(cls)
        if c is None:
            raise KeyError(f"{self.name} has no {cls.key}")
        return c

    def count(self, item: str, containers: tuple[str, ...] | None = None) -> int:
        """How many of `item` this entity holds, across `containers` (default: all)."""
        names = containers if containers is not None else tuple(self.containers)
        return sum(self.containers.get(c, {}).get(item, 0) for c in names)


@dataclass
class Location:
    """A scene node: its definition (static) plus state components (mutable)."""

    definition: Definition
    state: dict[str, Component] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.definition.id

    @property
    def name(self) -> str:
        return self.definition.name  # type: ignore[attr-defined]

    @property
    def tags(self) -> dict:
        return self.definition.tags  # type: ignore[attr-defined]

    @property
    def exits(self) -> list[str]:
        return list(self.definition.exits)  # type: ignore[attr-defined]

    def get(self, cls: type[C]) -> C | None:
        c = self.state.get(cls.key)
        return c if isinstance(c, cls) else None
