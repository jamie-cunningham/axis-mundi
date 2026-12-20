"""The Flow kit: fights as instances, against foes and other players."""

import pytest
from arena_game import ARENA, arena_systems

from axis_mundial.testing import FakeClock, Player, make_world, run_for


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def world(clock):
    return make_world(arena_systems(), ARENA, clock=clock, seed=5)


@pytest.fixture
def ada(world):
    return Player.join(world, "Ada")


def seen(world, name):
    return [e for e in world.by_name["body"].seen if e.name == name]


def fight_view(p):
    inst = p.instance()
    return inst["view"] if inst else None


def test_new_characters_get_the_starting_kit(ada):
    from axis_mundial.kits.flow import Kit

    assert ada.entity.get(Kit).techniques[0] == "strike"


def test_view_and_content_show_the_kit(world, ada):
    v = ada.view()["systems"]["flow"]
    assert v["kit"][0] == "strike" and v["auto"] is False
    strike = world.content_view()["systems"]["flow"]["techniques"]["strike"]
    assert strike["damage"] > 0 and "reach" in strike


def test_encounter_event_opens_a_fight(world, ada):
    ada.act("go", "field")
    assert ada.act("explore").ok
    v = fight_view(ada)
    assert ada.instance()["kind"] == "flow"
    assert v["foe"]["name"] == "Wolf" and v["range"] == "far"
    assert v["me"]["hp"] == 50 and v["me"]["max_energy"] == 30
    labels = [a["label"] for a in ada.instance()["affordances"]]
    assert "Strike" in labels and "Auto" in labels


def test_moves_reach_and_damage(world, clock, ada):
    ada.act("spar", "post")
    assert ada.act("use", technique="strike").ok
    run_for(world, clock, 0.5)
    v = fight_view(ada)
    assert v["foe"]["hp"] == 1000  # strike only reaches near; we start far
    run_for(world, clock, 1.0)
    ada.act("use", technique="dash")
    run_for(world, clock, 0.5)
    v = fight_view(ada)
    assert v["range"] == "near"
    assert v["foe"]["hp"] == 1000 - 3  # 6 * damage_scale 0.5
    assert v["me"]["cooldowns"]["dash"] > 0
    events = [e for u in ada.updates() for e in u["events"]]
    assert {"miss", "range", "hit"} <= {e["type"] for e in events}
    assert all(e["side"] in ("me", "foe", None) for e in events)


def test_victory_writes_back_and_reports(world, clock, ada):
    ada.act("spar", "dummy")
    ada.act("use", technique="dash")
    run_for(world, clock, 2.0)
    ada.act("use", technique="strike")
    run_for(world, clock, 2.0)
    assert ada.instance() is None
    ended = seen(world, "flow.ended")[0]
    assert ended.actor == ada.id
    assert ended.data["result"] == "won" and ended.data["foes"] == ["dummy"]
    assert ended.data["uses"] == {"dash": 1, "strike": 1}
    assert ada.entity.resources["stamina"] < 30  # energy written back
    assert "You defeat the Dummy." in ada.entity.journal
    assert ada.updates()[-1]["view"]["result"] == "won"


def test_defeat_emits_the_defeat_event(world, clock, ada):
    world.get(ada.id).resources["hp"] = 3.0
    ada.act("go", "field")
    ada.act("spar", "brute")
    run_for(world, clock, 10)
    assert ada.instance() is None
    assert seen(world, "flow.ended")[0].data["result"] == "lost"
    assert seen(world, "entity.died")[0].actor == ada.id
    assert ada.entity.resources["hp"] == 0


def test_fleeing(world, clock, ada):
    ada.act("spar", "post")
    ada.act("use", technique="flee")
    run_for(world, clock, 3.0)
    assert ada.instance() is None
    assert seen(world, "flow.ended")[0].data["result"] == "fled"
    assert not seen(world, "entity.died")


def test_pvp_hides_disguises_and_parries_stagger(world, clock, ada):
    bo = Player.join(world, "Bo")
    assert ada.act("duel", bo.id).ok
    assert fight_view(bo)["foe"]["name"] == "Ada"
    ada.act("use", technique="feint")
    run_for(world, clock, 0.5)
    assert fight_view(ada)["me"]["cast"]["technique"] == "feint"
    assert fight_view(bo)["foe"]["cast"]["technique"] == "heavy"
    casts = [e for u in bo.updates() for e in u["events"] if e["type"] == "cast"]
    assert casts[0]["technique"] == "heavy" and casts[0]["side"] == "foe"
    assert "shown" not in casts[0]

    # Bo parries the "heavy blow": the feint baits it and Bo is exposed.
    bo.act("use", technique="parry")
    run_for(world, clock, 1.0)
    assert "exposed" in fight_view(bo)["me"]["statuses"]


def test_auto_fill_plays_for_you(world, clock, ada):
    ada.act("spar", "dummy")
    assert ada.act("auto", on=True).ok
    assert fight_view(ada)["auto"]
    run_for(world, clock, 20)
    assert ada.instance() is None
    assert seen(world, "flow.ended")[0].data["result"] == "won"


def test_a_bad_range_in_data_is_reported(tmp_path):
    import shutil

    shutil.copytree(ARENA, tmp_path / "d")
    f = tmp_path / "d" / "combat.toml"
    f.write_text(f.read_text().replace('move = "near"', 'move = "orbit"'))
    with pytest.raises(ValueError, match="orbit"):
        make_world(arena_systems(), tmp_path / "d")


def test_auto_play_preference_is_kept(world, clock, ada):
    from axis_mundial.kits.flow import Kit

    ada.act("spar", "dummy")
    ada.act("auto", on=True)
    run_for(world, clock, 20)
    assert ada.entity.get(Kit).auto
    ada.act("spar", "post")
    assert fight_view(ada)["auto"]


def test_unknown_techniques_are_dropped(world, ada):
    from axis_mundial.kits.flow import Kit

    world.get(ada.id).components[Kit.key] = Kit(techniques=["strike", "gone"])
    ada.act("spar", "post")
    assert [a["label"] for a in ada.instance()["affordances"]][:1] == ["Strike"]
    assert len(ada.instance()["affordances"]) == 2  # Strike + Auto
