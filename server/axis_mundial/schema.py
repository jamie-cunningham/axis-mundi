"""Typed data: components (state on entities and locations) and definitions
(content records loaded from data files).

Both are Pydantic models a game declares. Core never looks inside them: it
stores, validates, migrates and ships them to the client, and generates
TypeScript types from them (see `axis_mundial.typegen`).
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from typing import Annotated, Any, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict

_refs: ContextVar[list[tuple[str, str]] | None] = ContextVar("axis_mundial_refs", default=None)


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


class Component(BaseModel):
    """Typed state attached to an entity or a location.

    Subclass it with fields. Each component class is stored under its `key`
    (the snake-cased class name unless set). Bump `version` and override
    `migrate` when you change the fields of a component that is already in
    saves.

    Example:
        ```python
        class Cultivation(Component):
            stage: int = 0
            progress: float = 0.0
        ```
    """

    model_config = ConfigDict(validate_assignment=True)

    key: ClassVar[str] = ""
    version: ClassVar[int] = 1

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        if "key" not in cls.__dict__:
            cls.key = _snake(cls.__name__)

    @classmethod
    def migrate(cls, data: dict, version: int) -> dict:
        """Upgrade saved `data` written at `version` to the current version.

        Called only when the saved version is older. Override it; the default
        returns the data unchanged.
        """
        return data


class Definition(BaseModel):
    """One content record from a data file, such as an item or a location.

    A system declares which definition kinds it reads in `System.definitions`.
    Records live in any `.toml` file in the game's data folder, as
    `[<kind>.<id>]` tables. Unknown fields are errors, so typos fail at boot.
    Use `Ref` for fields that name other definitions.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str


class Settings(BaseModel):
    """A system's settings, read from `[config.<system name>]` in the data."""

    model_config = ConfigDict(extra="forbid", frozen=True)


def _check_ref(kind: str):
    def record(value: str) -> str:
        found = _refs.get()
        if found is not None:
            found.append((kind, value))
        return value

    return record


def Ref(kind: str) -> Any:
    """A string field that must name a definition of `kind`.

    Checked after every data file has loaded, so records can refer to each
    other in any order. Works inside lists, dicts and nested models.

    Example:
        ```python
        class Drop(BaseModel):
            item: Ref("items")
            chance: float
        ```
    """
    return Annotated[str, AfterValidator(_check_ref(kind))]


class collect_refs:
    """Collect every `Ref` value validated inside the block."""

    def __enter__(self) -> list[tuple[str, str]]:
        self.found: list[tuple[str, str]] = []
        self._token = _refs.set(self.found)
        return self.found

    def __exit__(self, *exc: object) -> None:
        _refs.reset(self._token)
