"""Loop tests for the engine: register, travel, explore, fight, craft, items."""

import asyncio
import random

import pytest
from conftest import C, Hero

from axis_mundial import crafting
from axis_mundial.game import GameError


def test_register_and_unique_names(game):
    p = game.register("Lin Feng")
    assert isinstance(p, Hero) and game.by_token(p.token) is p
    assert p.location == C.start_zone and p.log[-1] == "Lin Feng arrives in the square."
    with pytest.raises(GameError):
        game.register("lin feng")
    with pytest.raises(GameError):
        game.register("x")


def test_new_character_starts_with_full_pools_and_kit(game):
    p = game.register("Full")
    s = game.state(p)
    assert s["hp"] == s["max_hp"] == 70 and s["energy"] == s["max_energy"] == 40
    assert s["title"] == "Level 1" and p.kit == list(C.starting_kit)


def test_game_fields_persist_through_the_store(game):
    p = game.register("Saved")
    p.level = 4
    game.save(p)
    again = game.store.by_token(p.token)
    assert isinstance(again, Hero) and again.level == 4


def test_unknown_zone_keys_reach_the_game(game):
    assert C.zones["square"].extra == {"calm": 1.5}
    p = game.register("Calm")
    assert game.state(p)["location"]["calm"] == 1.5


def test_haul_banks_somewhere_safe(game):
    p = game.register("Yun")
    game.travel(p, "gate")
    game.travel(p, "woods")
    p.haul = {"herb": 3}
    game.travel(p, "gate")
    assert p.haul == {} and p.inventory["herb"] == 3


def test_travel_needs_an_exit(game):
    p = game.register("Lost")
    with pytest.raises(GameError):
        game.travel(p, "ridge")


def test_crafting_known_recipe_can_succeed():
    rng = random.Random(0)
    b = crafting.start(C, {"herb": 1, "flower": 1}, rng)
    assert b.recipe and b.recipe.id == "potion"
    lo, hi = b.recipe.band
    mid = (lo + hi) / 2
    while not b.done:
        # A sensible player: read the drift, then correct toward the band's middle.
        nxt = b.heat + b.pending_drift
        move = "raise" if nxt < mid - 7 else "lower" if nxt > mid + 7 else "hold"
        crafting.tend(C, b, move, rng)
    item, qty = crafting.result(C, b)
    assert item == "potion" and qty >= 1


def test_crafting_unknown_mix_is_the_fail_item():
    rng = random.Random(0)
    b = crafting.start(C, {"fang": 3}, rng)
    assert b.steps == C.crafting.fail_steps
    while not b.done:
        crafting.tend(C, b, "hold", rng)
    assert crafting.result(C, b) == ("slag", 1)


def test_crafting_needs_the_station(game):
    p = game.register("Brew")
    p.inventory = {"herb": 1, "flower": 1}
    with pytest.raises(GameError):
        game.craft_start(p, {"herb": 1, "flower": 1})
    game.travel(p, "workshop")
    game.craft_start(p, {"herb": 1, "flower": 1})
    assert p.inventory == {} and game.state(p)["crafting"]["step"] == 0
    for _ in range(3):
        out = game.craft_tend(p, "hold")
    assert out["result"] is not None and p.id not in game.batches


@pytest.mark.parametrize("mode", ["gcd", "beat"])
async def test_fight_runs_to_an_end_and_applies_results(game, mode):
    p = game.register("Shen")
    p.location = "woods"
    game.set_combat_mode(p, mode)
    game.set_auto_fill(p, True)  # let auto-fill play our side
    session = game.start_combat(p, "wolf")
    assert session.mode == mode
    for _ in range(800):
        await asyncio.sleep(0.02)
        if p.id not in game.combats:
            break
    assert p.id not in game.combats
    assert p.log[-1].startswith(("You defeat", "You fall", "You escape"))


async def test_fights_use_and_return_the_persistent_energy_pool(game):
    p = game.register("Pool")
    p.location = "woods"
    p.energy = 7
    session = game.start_combat(p, "wolf")
    assert session.sides[0].fighter.energy == 7
    session.sides[0].fighter.energy = 3
    session.sides[1].fighter.hp = 0  # end it
    for _ in range(200):
        await asyncio.sleep(0.01)
        if p.id not in game.combats:
            break
    assert p.id not in game.combats
    assert p.energy == pytest.approx(session.sides[0].fighter.energy)


async def test_death_in_wild_loses_haul_and_respawns(game):
    p = game.register("Ruo")
    p.location = "ridge"
    p.haul = {"herb": 4}
    summary: dict = {}
    game._die(p, summary)
    assert p.haul == {} and summary["lost"] == {"herb": 4}
    assert p.location == C.death.respawn and p.hp == round(70 * 0.3)
    assert p.log[-1].startswith("You fall.")


async def test_one_press_use_reaches_both_systems(game):
    p = game.register("Press")
    p.location = "woods"
    p.kit = ["strike", "close_in", "sidestep"]  # an old save's kit is repaired
    game.set_combat_mode(p, "gcd")
    s = game.start_combat(p, "wolf")
    assert "close_in" not in p.kit and "dash_strike" in p.kit
    await game.combat_input(p, {"type": "use", "action": "dash_strike"})
    assert s.fight.f[0].queued == "dash_strike"
    s.outcome = "fled"
    await asyncio.sleep(0.05)

    game.set_combat_mode(p, "beat")
    game.beat_seconds = 5.0
    s = game.start_combat(p, "wolf")
    await asyncio.sleep(0.01)
    await game.combat_input(p, {"type": "use", "action": "strike"})
    me = s.sides[0]
    assert me.selection == "strike" and me.committed
    s.outcome = "fled"


def test_combat_mode_validation(game):
    p = game.register("Moder")
    assert game.state(p)["combat_mode"] == C.combat.mode
    with pytest.raises(GameError):
        game.set_combat_mode(p, "turn-based")


def test_items_restore_pools(game):
    p = game.register("Pill")
    p.hp, p.energy = 1, 1
    game.use_item(p, "potion")
    p.inventory["tonic"] = 1
    game.use_item(p, "tonic")
    assert p.hp == 41 and p.energy == 11
    with pytest.raises(GameError):
        game.use_item(p, "tonic")  # none left
    with pytest.raises(GameError):
        game.use_item(p, "herb")  # not usable


def test_exploring_while_injured_is_refused(game):
    p = game.register("Hurt")
    p.location = "woods"
    p.hp = 0.4
    with pytest.raises(GameError):
        asyncio.run(game.explore(p))


def test_old_saves_load(game):
    old = {
        "id": "x",
        "name": "Old",
        "token": "t",
        "hp": 20,
        "gone_field": 1,
        "location": "somewhere_removed",
        "last_tick": 0,
    }
    p = Hero.from_dict(old)
    game._players[p.id] = p
    s = game.state(p)
    assert p.location == C.death.respawn and s["energy"] == 40


def test_http_api_roundtrip(game):
    from fastapi.testclient import TestClient

    from axis_mundial.app import create_app

    client = TestClient(create_app(game=game))
    assert client.get("/api/content").json()["energy_name"] == "Stamina"
    r = client.post("/api/register", json={"name": "Api Tester"})
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.post("/api/travel", json={"to": "gate"}, headers=h).status_code == 200
    assert client.post("/api/travel", json={"to": "ridge"}, headers=h).status_code == 400
    assert (
        client.post("/api/craft/start", json={"ingredients": {"herb": 1}}, headers=h).status_code
        == 400
    )
    assert client.get("/api/state").status_code == 401
    with client.websocket_connect(f"/ws?token={r.json()['token']}") as ws:
        kinds = {ws.receive_json()["type"] for _ in range(3)}
        assert {"chat_history", "presence", "state"} <= kinds
        ws.send_json({"type": "chat", "text": "hello"})
        for _ in range(5):
            m = ws.receive_json()
            if m["type"] == "chat":
                assert m["message"]["text"] == "hello"
                break
        else:
            raise AssertionError("no chat echo")


def test_games_extend_the_api(game):
    from fastapi import Depends
    from fastapi.testclient import TestClient

    from axis_mundial.app import create_app

    def extend(router, deps):
        @router.post("/api/level_up")
        def level_up(p=Depends(deps.player), g=Depends(deps.game)):
            p.level += 1
            g.save(p)
            return g.state(p)

    client = TestClient(create_app(game=game, extend=extend))
    tok = client.post("/api/register", json={"name": "Grower"}).json()["token"]
    s = client.post("/api/level_up", headers={"Authorization": f"Bearer {tok}"}).json()
    assert s["title"] == "Level 2" and s["max_hp"] == 80
