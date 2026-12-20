"""Explore, loot and haul kits on the fixture world."""

import pytest
from conftest import DATA, systems

from axis_mundial.content import load_content
from axis_mundial.core import CORE_SYSTEMS
from axis_mundial.kits.explore import Explore
from axis_mundial.testing import make_world


def go_woods(p):
    p.act("go", "gate")
    p.act("go", "woods")


def test_explore_gathers_into_haul_and_costs_stamina(ada):
    go_woods(ada)
    seen = set()
    for _ in range(6):
        r = ada.act("explore")
        assert r.ok
        seen.add(r.reply["kind"])
    assert ada.entity.resources["stamina"] == 0
    assert seen >= {"gather", "event"}
    assert ada.entity.containers["haul"]["herb"] > 0
    assert any(line.startswith("You gather") for line in ada.entity.journal)


def test_haul_banks_in_safe_places(ada):
    go_woods(ada)
    for _ in range(3):
        ada.act("explore")
    carried = dict(ada.entity.containers["haul"])
    assert carried
    ada.act("go", "gate")
    assert ada.entity.containers["haul"] == {} and ada.entity.containers["bank"] == carried
    assert ada.entity.journal[-1].startswith("You stow your haul")


def test_haul_lost_on_death_and_loot(world, ada):
    go_woods(ada)
    ada.entity.resources["hp"] = 30
    ada.entity.resources["stamina"] = 1000
    looted = died = False
    for _ in range(40):
        before = dict(ada.entity.containers["haul"])
        ada.act("explore")
        if "pelt" in ada.entity.containers["haul"] and "pelt" not in before:
            looted = True
        if ada.entity.location == "square":
            died = True
            assert ada.entity.containers["haul"] == {}
            assert (
                any(line.startswith("Your haul is lost") for line in ada.entity.journal)
                or not before
            )
            break
        ada.entity.resources["hp"] = min(ada.entity.resources["hp"], 30)
    assert looted or died


def test_explore_validation(tmp_path):
    (tmp_path / "d.toml").write_text(
        '[settings.world]\nstart = "a"\n'
        '[locations.a]\nname = "A"\ntags = { explore = "missing" }\n'
        '[explore_tables.t]\nentries = [{ kind = "gather" }, { kind = "event" }]\n'
    )
    with pytest.raises(ValueError) as e:
        load_content(tmp_path, [s() for s in CORE_SYSTEMS] + [Explore()])
    msg = str(e.value)
    assert "unknown explore table 'missing'" in msg
    assert "gather needs an item" in msg and "event needs a name" in msg


def test_data_for_a_missing_kit_is_an_error(clock):
    with pytest.raises(ValueError) as e:
        make_world([s for s in systems() if s.name == "explore"], DATA, clock=clock)
    assert "unknown table [loot_tables]" in str(e.value)
    assert "no system called 'haul'" not in str(e.value)  # haul has no settings in the data
