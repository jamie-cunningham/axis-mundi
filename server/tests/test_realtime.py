"""Rules tests for tick-queued GCD combat ("gcd" mode)."""

import random

import pytest
from conftest import DATA

from axis_mundial.combat import ai
from axis_mundial.combat.engine import Arena
from axis_mundial.combat.realtime import Fight, RtFighter
from axis_mundial.combat.rt_session import RtCombatSession
from axis_mundial.content import load_content

C = load_content(DATA)
T = C.gcd.ticks
SCALE = C.gcd.damage_scale


def fighter(name="A", hp=200, energy=40, power=1.0, kit=None):
    return RtFighter(
        name=name,
        hp=hp,
        max_hp=hp,
        energy=energy,
        max_energy=50,
        power=power,
        kit=list(kit or C.starting_kit) + ["charge", "claw"],
        can_flee=True,
    )


def fight(range_="near", **kw):
    a, b = fighter(**kw), fighter("B", **kw)
    return Fight(a, b, C, random.Random(0), Arena(range=range_)), a, b


def run(f, n):
    events = []
    for _ in range(n):
        events += f.step()
    return events


def dmg(aid, mult=1.0):
    return round(C.actions[aid].damage * SCALE * mult)


def test_press_fires_on_next_tick_and_sets_recovery():
    f, a, b = fight()
    f.press(0, "strike")
    ev = f.step()
    assert any(e["type"] == "hit" and e["who"] == 0 for e in ev)
    assert b.hp == 200 - dmg("strike")
    assert a.ready_at == T(C.actions["strike"].recovery)


def test_press_during_recovery_is_buffered_then_fires():
    f, a, b = fight()
    f.press(0, "strike")
    f.step()
    f.press(0, "strike")  # still recovering: waits in the buffer
    f.step()
    assert b.hp == 200 - dmg("strike")
    assert a.queued == "strike"
    run(f, T(C.actions["strike"].recovery))
    assert b.hp == 200 - 2 * dmg("strike")


def test_stale_press_drops_after_buffer():
    f, a, _b = fight()
    a.ready_at = 100
    f.press(0, "strike")
    run(f, T(C.gcd.buffer_seconds) + 2)
    assert a.queued is None


def test_newest_press_replaces_queued_one():
    f, a, _b = fight()
    a.ready_at = 1
    f.press(0, "strike")
    f.press(0, "guard")
    run(f, 2)
    assert a.defending == "guard" or a.cooldowns.get("guard")


def test_own_cooldown_blocks_reuse():
    f, _a, _b = fight()
    f.press(0, "guard")
    f.step()
    run(f, T(C.actions["guard"].recovery))
    f.press(0, "guard")
    ev = f.step()
    assert any(e["type"] == "fizzle" for e in ev)


def test_cast_bar_then_release_reaches_far():
    f, a, b = fight("far")
    f.press(0, "heavy_blow")
    ev = f.step()
    assert a.cast and a.cast.action == "heavy_blow"
    assert any(e["type"] == "cast" for e in ev)
    view = a.public(f.now, C, own=False)
    assert view["cast"]["name"] == "Heavy Blow" and view["cast"]["left"] > 0
    run(f, T(C.actions["heavy_blow"].cast))
    assert a.cast is None
    assert b.hp == 200 - dmg("heavy_blow")


def test_strike_interrupts_a_cast():
    f, a, b = fight()
    f.press(0, "heavy_blow")
    f.step()
    f.press(1, "strike")
    ev = f.step()
    assert any(e["type"] == "interrupted" and e["who"] == 0 for e in ev)
    assert a.cast is None
    run(f, 5)
    assert b.hp == 200  # the heavy blow never landed


def test_uninterruptible_cast_ignores_strikes():
    f, a, _b = fight()
    f.press(0, "charge")
    f.step()
    f.press(1, "strike")
    f.step()
    assert a.cast and a.cast.action == "charge"


def test_timed_leap_dodges_release():
    f, _a, b = fight()
    f.press(0, "heavy_blow")
    f.step()
    cast = T(C.actions["heavy_blow"].cast)
    # Wait until the window covers the release tick, then jump.
    run(f, cast - T(C.actions["leap"].active))
    f.press(1, "leap")
    ev = run(f, 3)
    assert any(e["type"] == "evade" and e["who"] == 1 for e in ev)
    assert b.hp == 200


def test_early_leap_is_wasted():
    f, _a, b = fight()
    f.press(0, "charge")
    f.press(1, "leap")
    run(f, T(C.actions["charge"].cast) + 1)
    assert b.hp < 200


def test_parry_staggers_striker_and_breaks_their_tempo():
    f, a, b = fight()
    f.press(1, "guard")
    f.step()
    f.press(0, "strike")
    ev = f.step()
    assert any(e["type"] == "parry" and e["who"] == 1 for e in ev)
    assert "staggered" in a.statuses
    assert b.hp == 200 - dmg("strike", 0.25)
    assert a.busy(f.now, C)


def test_parry_is_crushed_by_technique():
    f, _a, b = fight()
    f.press(0, "heavy_blow")
    f.step()
    run(f, T(C.actions["heavy_blow"].cast) - 1)
    f.press(1, "guard")
    f.step()
    assert b.hp == 200 - dmg("heavy_blow", 1.25)


def test_feint_shows_a_disguise_and_baits_a_parry():
    f, a, b = fight()
    f.press(0, "feint")
    f.step()
    seen = a.public(f.now, C, own=False)["cast"]
    assert seen["action"] == "heavy_blow"  # the opponent sees a heavy blow
    assert a.public(f.now, C, own=True)["cast"]["action"] == "feint"
    run(f, T(C.actions["feint"].cast) - 1)
    f.press(1, "guard")
    ev = f.step()
    assert any(e["type"] == "baited" for e in ev)
    assert "exposed" in b.statuses


def test_feint_into_nothing_does_nothing():
    f, _a, b = fight()
    f.press(0, "feint")
    ev = run(f, T(C.actions["feint"].cast) + 1)
    assert any(e["type"] == "feint" for e in ev)
    assert b.hp == 200 and not b.statuses


def test_exposed_takes_more_damage():
    f, _a, b = fight()
    b.statuses["exposed"] = 10
    f.press(0, "strike")
    f.step()
    assert b.hp == 200 - dmg("strike", 1.5)


def test_dash_strike_closes_distance_and_hits():
    f, _a, b = fight("far")
    f.press(0, "dash_strike")
    ev = f.step()
    assert f.arena.range == "near"
    assert any(e["type"] == "range" for e in ev)
    assert b.hp == 200 - dmg("dash_strike")


def test_strike_misses_at_far():
    f, _a, b = fight("far")
    f.press(0, "strike")
    ev = f.step()
    assert any(e["type"] == "miss" for e in ev) and b.hp == 200


def test_step_back_dodges_strike_by_range():
    f, _a, b = fight("near")
    f.press(0, "strike")
    f.press(1, "step_back")
    f.step()
    assert f.arena.range == "far" and b.hp == 200


def test_fragile_recover_broken_by_any_hit():
    f, a, b = fight(energy=10)
    b.energy = 40
    f.press(1, "heavy_blow")  # not an interrupting action, but recover is fragile
    f.step()
    f.press(0, "recover")  # starts just before the heavy blow releases
    ev = run(f, T(C.actions["heavy_blow"].cast))
    assert any(e["type"] == "interrupted" and e["who"] == 0 for e in ev)
    assert a.cast is None
    assert a.energy < 10 + C.actions["recover"].gain


def test_recover_completes_and_restores_energy():
    f, a, _b = fight(energy=10)
    f.press(0, "recover")
    run(f, T(C.actions["recover"].cast) + 1)
    assert a.energy >= 10 + C.actions["recover"].gain


def test_not_enough_energy_fizzles():
    f, a, _b = fight(energy=1)
    f.press(0, "heavy_blow")
    ev = f.step()
    assert any(e["type"] == "fizzle" for e in ev) and a.cast is None


def test_energy_regenerates_each_tick():
    f, a, _b = fight(energy=0)
    run(f, 4)
    assert a.energy == pytest.approx(4 * C.gcd.energy_regen * C.gcd.tick_seconds)


def test_simultaneous_strikes_trade():
    f, a, b = fight()
    f.press(0, "strike")
    f.press(1, "strike")
    f.step()
    assert a.hp == b.hp == 200 - dmg("strike")


@pytest.mark.parametrize("enemy", list(C.enemies))
def test_ai_vs_auto_fill_fights_end(enemy):
    """Sim: AI-driven fights finish in a sensible time with real exchanges."""
    lengths = []
    for seed in range(20):
        rng = random.Random(seed)
        e = C.enemies[enemy]
        # A fresh low-level character: 68 hp, 33 energy (60% full), power 1.07.
        me = RtFighter("P", 68, 68, 20, 33, 1.07, list(C.starting_kit))

        async def send(_):
            pass

        s = RtCombatSession(C, me, e, send, auto_fill=True, rng=rng)
        while s.outcome is None and s.fight.now < 2000:
            s.tick()
        assert s.outcome in ("victory", "defeat")
        lengths.append(s.fight.now * C.gcd.tick_seconds)
    avg = sum(lengths) / len(lengths)
    assert 8 <= avg <= 180, avg


def test_rt_brain_answers_a_visible_cast():
    """A perfect reader with instant reactions dodges or interrupts a heavy blow."""
    profile = {"weights": {}, "read": 1.0, "react": [0, 0], "pace": 0.0}
    answered = 0
    for seed in range(20):
        f, a, b = fight()
        brain = ai.RtBrain(profile, C, random.Random(seed))
        f.press(0, "heavy_blow")
        for _ in range(T(C.actions["heavy_blow"].cast) + 1):
            if not b.busy(f.now, C) and not b.queued:
                pick = brain.decide(b, a, f.now, f.arena.range)
                if pick:
                    f.press(1, pick)
            f.step()
        answered += b.hp == 200 or b.hp > 200 - dmg("heavy_blow")
    assert answered >= 18


def test_player_view_hides_feint_from_events():
    me = fighter()

    async def send(_):
        pass

    s = RtCombatSession(C, me, C.enemies["bandit"], send, rng=random.Random(0))
    s.fight.press(1, "feint")
    s.sides[1].fighter.energy = 30
    events = s.tick()
    casts = [e for e in events if e["type"] == "cast" and e["side"] == "foe"]
    assert casts and casts[0]["action"] == "heavy_blow"
    assert s.view()["foe"]["cast"]["action"] == "heavy_blow"
