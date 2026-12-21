"""The tiers stay honest: core never imports kits, kits use only the public API."""

import ast
from pathlib import Path

PKG = Path(__file__).parents[1] / "axis_mundial"
PUBLIC = {
    "instance",
    "context",
    "effects",
    "events",
    "schema",
    "system",
    "entity",
    "content",
    "core",
    "groups",
    "trade",
    "npc",
    "ledger",
    "triggers",
}


def imports(path: Path) -> list[tuple[int, str | None]]:
    tree = ast.parse(path.read_text())
    return [(n.level, n.module) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]


def test_core_never_imports_kits():
    for f in PKG.glob("*.py"):
        for _level, module in imports(f):
            assert not (module or "").startswith("kits"), f
            assert "axis_mundial.kits" not in (module or ""), f


def test_kits_import_only_public_modules():
    for f in (PKG / "kits").glob("*.py"):
        for level, module in imports(f):
            if level == 2:
                assert module in PUBLIC, f"{f.name} imports ..{module}"
            assert level != 1 or module is None, f"kits don't import each other: {f.name}"
