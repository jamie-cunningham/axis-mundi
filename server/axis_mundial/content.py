"""Content: every definition, setting and text template, loaded and checked.

The game's data folder holds `.toml` files (any names, subfolders allowed).
Each top-level table is one of:

    [<kind>.<id>]          a definition record, for a kind some system declares
    [settings.<system>]    one system's settings
    [text]                 player-facing text templates, overriding defaults

Loading fails fast with every problem listed: unknown tables or fields,
duplicate ids, bad values, and `Ref` fields naming records that don't exist.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from .schema import Definition, Settings, collect_refs

if TYPE_CHECKING:
    from .system import System


@dataclass
class Content:
    """Loaded content. Read-only by convention: restart to change data."""

    defs: dict[str, dict[str, Definition]] = field(default_factory=dict)
    settings: dict[str, Settings | None] = field(default_factory=dict)
    texts: dict[str, str] = field(default_factory=dict)

    def get(self, kind: str, id: str) -> Any:
        """One definition; raises `KeyError` if it doesn't exist."""
        return self.defs[kind][id]

    def all(self, kind: str) -> dict[str, Any]:
        """Every definition of a kind, by id (empty if none)."""
        return self.defs.get(kind, {})


def _kinds(systems: Iterable[System]) -> tuple[dict[str, type[Definition]], list[str]]:
    kinds: dict[str, type[Definition]] = {}
    problems = []
    for s in systems:
        for kind, model in s.definitions.items():
            have = kinds.get(kind)
            if have is None or issubclass(model, have):
                kinds[kind] = model
            elif not issubclass(have, model):
                problems.append(
                    f"definition kind {kind!r}: {model.__name__} ({s.name}) and "
                    f"{have.__name__} conflict; one must subclass the other"
                )
    return kinds, problems


def _errors(where: str, e: ValidationError) -> list[str]:
    out = []
    for err in e.errors():
        loc = ".".join(str(p) for p in err["loc"])
        out.append(f"{where}{'.' + loc if loc else ''}: {err['msg']}")
    return out


def load_content(data_dir: str | Path, systems: Iterable[System]) -> Content:
    """Load and validate every data file in `data_dir` for these systems.

    Raises:
        ValueError: listing every problem found.
    """
    systems = list(systems)
    kinds, problems = _kinds(systems)
    raw: dict[str, dict[str, tuple[str, dict]]] = {k: {} for k in kinds}
    raw_settings: dict[str, dict] = {}
    texts: dict[str, str] = {}
    for s in systems:
        texts.update(s.texts)

    data_dir = Path(data_dir)
    files = sorted(data_dir.rglob("*.toml")) if data_dir.exists() else []
    for path in files:
        name = str(path.relative_to(data_dir))
        try:
            with open(path, "rb") as f:
                doc = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            problems.append(f"{name}: {e}")
            continue
        for table, body in doc.items():
            if table == "settings":
                for sys_name, values in body.items():
                    raw_settings.setdefault(sys_name, {}).update(values)
            elif table == "text":
                texts.update({k: str(v) for k, v in body.items()})
            elif table in kinds:
                for rid, rec in body.items():
                    if rid in raw[table]:
                        problems.append(
                            f"{table}.{rid}: defined in {raw[table][rid][0]} and {name}"
                        )
                    raw[table][rid] = (name, rec)
            else:
                problems.append(f"{name}: unknown table [{table}] (no system reads it)")

    refs: list[tuple[str, str, str]] = []  # (where, kind, id)
    defs: dict[str, dict[str, Definition]] = {k: {} for k in kinds}
    for kind, records in raw.items():
        model = kinds[kind]
        for rid, (_, rec) in records.items():
            where = f"{kind}.{rid}"
            if not isinstance(rec, dict):
                problems.append(f"{where}: must be a table")
                continue
            with collect_refs() as found:
                try:
                    defs[kind][rid] = model.model_validate({**rec, "id": rid})
                except ValidationError as e:
                    problems.extend(_errors(where, e))
            refs += [(where, k, v) for k, v in found]

    settings: dict[str, Settings | None] = {}
    known = {s.name for s in systems}
    for sys_name in raw_settings:
        if sys_name not in known:
            problems.append(f"[settings.{sys_name}]: no system called {sys_name!r}")
    for s in systems:
        if s.settings is None:
            settings[s.name] = None
            if raw_settings.get(s.name):
                problems.append(f"[settings.{s.name}]: this system has no settings")
            continue
        with collect_refs() as found:
            try:
                settings[s.name] = s.settings.model_validate(raw_settings.get(s.name, {}))
            except ValidationError as e:
                problems.extend(_errors(f"settings.{s.name}", e))
        refs += [(f"settings.{s.name}", k, v) for k, v in found]

    for where, kind, value in refs:
        if kind not in defs:
            problems.append(f"{where}: refers to kind {kind!r}, which no system declares")
        elif value not in defs[kind]:
            problems.append(f"{where}: unknown {kind} {value!r}")

    content = Content(defs=defs, settings=settings, texts=texts)
    if not problems:
        for s in systems:
            problems.extend(s.validate(content))
    if problems:
        raise ValueError("Bad game data:\n  " + "\n  ".join(problems))
    return content
