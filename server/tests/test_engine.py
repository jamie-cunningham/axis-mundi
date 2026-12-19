"""Rules tests for the pure beat engine ("beat" mode)."""

import random

import pytest
from conftest import DATA

from axis_mundial.combat.engine import (
    CHANNEL,
    PASS,
    Arena,
    Fighter,
    available_actions,
    resolve_beat,
)
from axis_mundial.content import load_content

C = load_content(DATA)
KIT = [
    "strike",
    "guard",
    "feint",
    "leap",
    "recover",
    "heavy_blow",
    "dash_strike",
    "step_back",
]


def fighter(name="A", hp=100, energy=30, power=1.0):
    return Fighter(
        name=name, hp=hp, max_hp=hp, energy=energy, max_energy=50, power=power, kit=list(KIT)
    )


def beat(a, b, ca, cb, seed=0):
    return resolve_beat(a, b, ca, cb, C, random.Random(seed))


def test_strike_vs_pass_deals_base_damage():
    a, b = fighter(), fighter("B")
    oa, ob = beat(a, b, "strike", None)
    assert ob.action == PASS
    assert b.hp == 100 - C.actions["strike"].damage
    assert oa.damage_dealt == C.actions["strike"].damage


def test_guard_blocks_strike_and_staggers_attacker():
    a, b = fighter(), fighter("B")
    beat(a, b, "strike", "guard")
    assert b.hp == 100 - round(8 * 0.25)
    assert "staggered" in a.statuses
    # Staggered: next beat's choice is ignored.
    oa, _ = beat(a, b, "strike", None)
    assert oa.action == PASS
    assert "staggered" not in a.statuses


def test_feint_into_guard_exposes_then_bonus_damage():
    a, b = fighter(), fighter("B")
    beat(a, b, "feint", "guard")
    assert "exposed" in b.statuses
    hp = b.hp
    beat(a, b, "strike", None)
    assert hp - b.hp == round(8 * 1.5)


def test_strike_interrupts_technique_on_commit_beat():
    a, b = fighter(), fighter("B")
    oa, ob = beat(a, b, "heavy_blow", "strike")
    assert ob.damage_dealt == 8
    assert oa.interrupted
    assert a.channeling is None
    assert a.energy == 30 - C.actions["heavy_blow"].cost  # energy is still spent


def test_technique_windup_then_release_breaks_guard():
    a, b = fighter(), fighter("B")
    oa, _ = beat(a, b, "heavy_blow", "recover")
    assert oa.action == CHANNEL and a.channeling == "heavy_blow"
    # The tell is public while channeling.
    assert a.public(C)["tell"]["action"] == "heavy_blow"
    assert available_actions(a, C) == []  # locked while channeling
    oa, _ = beat(a, b, "strike", "guard")  # a's choice is ignored: it releases
    assert oa.action == "heavy_blow"
    assert b.hp == 100 - round(22 * 1.25)
    assert a.channeling is None


def test_leap_avoids_technique_release():
    a, b = fighter(), fighter("B")
    beat(a, b, "heavy_blow", None)
    _, ob = beat(a, b, None, "leap")
    assert ob.damage_taken == 0


def test_two_beat_windup_counts_down():
    a, b = fighter(), fighter("B")
    a.kit.append("charge")
    beat(a, b, "charge", None)
    assert a.channel_left == 1
    beat(a, b, None, None)
    assert a.channel_left == 0 and a.channeling == "charge"
    oa, _ = beat(a, b, None, None)
    assert oa.action == "charge" and oa.damage_dealt == 30


def test_not_enough_energy_is_a_pass():
    a, b = fighter(energy=5), fighter("B")
    oa, _ = beat(a, b, "heavy_blow", None)
    assert oa.action == PASS
    assert a.energy == 5 + C.beat.pass_gain


def test_power_ratio_scales_damage():
    a, b = fighter(power=1.5), fighter("B", power=1.0)
    beat(a, b, "strike", None)
    assert b.hp == 100 - 12


def test_mastery_grows_with_use():
    a, b = fighter(), fighter("B", hp=1000)
    for _ in range(10):
        beat(a, b, "strike", None)
    assert a.mastery["strike"] == 10


@pytest.mark.parametrize("enemy", list(C.enemies))
def test_enemy_kits_resolve(enemy):
    """Smoke test: every enemy action resolves against every player action."""
    e = C.enemies[enemy]
    for mine in KIT + [None]:
        for theirs in e.kit:
            a = fighter()
            b = Fighter(
                name=e.name,
                hp=e.hp,
                max_hp=e.hp,
                energy=e.energy,
                max_energy=e.energy,
                power=e.power,
                kit=list(e.kit),
            )
            for _ in range(4):
                beat(a, b, mine, theirs)


def test_strike_whiffs_at_far_range():
    a, b = fighter(), fighter("B")
    arena = Arena(range="far")
    oa, _ = resolve_beat(a, b, "strike", None, C, random.Random(0), arena)
    assert oa.whiffed and b.hp == 100


def test_step_back_makes_strike_miss_but_heavy_blow_reaches():
    a, b = fighter(), fighter("B")
    arena = Arena(range="near")
    oa, _ = resolve_beat(a, b, "strike", "step_back", C, random.Random(0), arena)
    assert arena.range == "far" and oa.whiffed
    resolve_beat(a, b, "heavy_blow", None, C, random.Random(0), arena)
    _, ob = resolve_beat(a, b, None, None, C, random.Random(0), arena)
    assert ob.damage_taken == 22


def test_dash_strike_closes_and_lands_same_beat():
    a, b = fighter(), fighter("B")
    arena = Arena(range="far")
    oa, _ = resolve_beat(a, b, "dash_strike", None, C, random.Random(0), arena)
    assert arena.range == "near" and oa.damage_dealt == C.actions["dash_strike"].damage


def test_opposite_moves_cancel():
    a, b = fighter(), fighter("B")
    arena = Arena(range="near")
    resolve_beat(a, b, "step_back", "dash_strike", C, random.Random(0), arena)
    assert arena.range == "near"


def test_every_category_is_in_the_starting_kit():
    cats = {C.actions[a].category for a in C.starting_kit}
    assert {"offense", "defense", "movement", "utility"} <= cats
