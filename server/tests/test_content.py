"""Loading data: every problem is reported at boot, with where it is."""

import pytest
from conftest import DATA, systems
from pydantic import Field

from axis_mundial.content import load_content
from axis_mundial.core import CORE_SYSTEMS, ItemDef
from axis_mundial.schema import Definition, Ref
from axis_mundial.system import System

BASE = """
[settings.world]
start = "a"
[locations.a]
name = "A"
"""


def load(tmp_path, text, extra=()):
    (tmp_path / "data.toml").write_text(BASE + text)
    return load_content(tmp_path, [s() for s in CORE_SYSTEMS] + list(extra))


def problems(tmp_path, text, extra=()):
    with pytest.raises(ValueError) as e:
        load(tmp_path, text, extra)
    return str(e.value)


def test_fixture_world_loads():
    c = load_content(DATA, [s() for s in CORE_SYSTEMS] + systems())
    assert c.get("locations", "woods").tags["explore"] == "woods"
    assert c.texts["explore.found"] == "You gather {qty} {item}."  # data overrides default
    assert c.settings["explore"].costs == {"stamina": 5}


def test_unknown_table_and_field(tmp_path):
    msg = problems(tmp_path, '[spells.x]\nname = "X"\n[items.y]\nname = "Y"\ncolour = 1\n')
    assert "unknown table [spells]" in msg
    assert "items.y.colour" in msg


def test_bad_reference(tmp_path):
    msg = problems(tmp_path, '[locations.b]\nname = "B"\nexits = ["nowhere"]\n')
    assert "locations.b: unknown locations 'nowhere'" in msg


def test_settings_problems(tmp_path):
    (tmp_path / "data.toml").write_text('[locations.a]\nname = "A"\n[settings.nope]\nx = 1\n')
    with pytest.raises(ValueError) as e:
        load_content(tmp_path, [s() for s in CORE_SYSTEMS])
    assert "settings.world.start: Field required" in str(e.value)
    assert "no system called 'nope'" in str(e.value)


def test_duplicate_ids_across_files(tmp_path):
    (tmp_path / "more").mkdir()
    (tmp_path / "more" / "x.toml").write_text('[locations.a]\nname = "Again"\n')
    msg = problems(tmp_path, "")
    assert "locations.a: defined in" in msg


class Weapon(ItemDef):
    damage: int = 0


class Arms(System):
    definitions = {"items": Weapon}


class Clash(Definition):
    name: str


class Clasher(System):
    definitions = {"items": Clash}


def test_a_game_can_extend_a_kind(tmp_path):
    c = load(tmp_path, '[items.sword]\nname = "Sword"\ndamage = 4\n', [Arms()])
    assert c.get("items", "sword").damage == 4


def test_conflicting_kinds(tmp_path):
    assert "conflict" in problems(tmp_path, "", [Clasher()])


class Recipe(Definition):
    makes: Ref("items")
    needs: dict[str, int] = Field(default_factory=dict)
    steps: list[Ref("items")] = Field(default_factory=list)


class Cooking(System):
    definitions = {"recipes": Recipe}

    def validate(self, content):
        return [f"recipes.{r.id}: no steps" for r in content.all("recipes").values() if not r.steps]


def test_refs_inside_lists_and_game_validators(tmp_path):
    msg = problems(
        tmp_path,
        '[items.egg]\nname = "Egg"\n[recipes.omelette]\nmakes = "omelette"\nsteps = ["egg", "milk"]\n',
        [Cooking()],
    )
    assert "unknown items 'omelette'" in msg and "unknown items 'milk'" in msg
    msg = problems(tmp_path, '[items.egg]\nname = "Egg"\n[recipes.r]\nmakes = "egg"\n', [Cooking()])
    assert "recipes.r: no steps" in msg
