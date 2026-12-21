"""0.5 features: groups, trades, shops, NPC controllers, ledgers, runtime
locations and data triggers, in the fixture world."""

from conftest import DATA, systems

from axis_mundial import effects as fx
from axis_mundial.context import Context
from axis_mundial.ledger import Draw
from axis_mundial.npc import npc_id
from axis_mundial.store import SqliteStore
from axis_mundial.testing import Player, make_world, run_for
from axis_mundial.triggers import Marks
from axis_mundial.world import UnitOfWork


def apply(world, *effects):
    uow = UnitOfWork(world)
    world.apply(uow, list(effects))
    return world.commit(uow)


def offer(p, action, target=None):
    return next(a for a in p.offers(action) if target is None or a["target"] == target)


# ----- groups --------------------------------------------------------------------
def test_form_invite_join_and_chat(world, ada, bo):
    form = offer(ada, "group_create")
    assert form["label"] == "Form a Party" and form["args"] == {"type": "party"}
    assert ada.act("group_create", **form["args"]).ok
    g = ada.view()["systems"]["groups"]["groups"][0]
    assert g["name"] == "Ada's Party" and g["role"] == "leader" and g["can"]["invite"]
    assert not ada.offers("group_create")  # exclusive: one party each

    inv = offer(ada, "group_invite", bo.id)
    assert inv["label"] == "Invite Bo to Ada's Party"
    assert ada.act("group_invite", bo.id, **inv["args"]).ok
    assert "Ada invites you to join Ada's Party." in bo.texts("notice")
    invites = bo.view()["systems"]["groups"]["invites"]
    assert invites[0]["by"] == "Ada"
    assert bo.act("group_join", g["id"]).ok
    members = ada.view()["systems"]["groups"]["groups"][0]["members"]
    assert [(m["name"], m["role"]) for m in members] == [("Ada", "leader"), ("Bo", "member")]
    assert "Bo joins Ada's Party." in ada.texts("group")

    assert bo.type("g anyone home?").ok
    assert "anyone home?" in ada.texts("group")
    msg = next(m for m in ada.messages if m.get("text") == "anyone home?")
    assert msg["name"] == "Bo" and msg["group_name"] == "Ada's Party"


def test_join_needs_a_live_invite(world, ada, bo, clock):
    ada.act("group_create", type="party")
    gid = ada.view()["systems"]["groups"]["groups"][0]["id"]
    assert not bo.act("group_join", gid).ok
    ada.act("group_invite", bo.id)
    clock.advance(301)
    r = bo.act("group_join", gid)
    assert not r.ok and r.error == "You have no invite to that group."


def test_leader_leaves_then_last_member_disbands(world, ada, bo):
    ada.act("group_create", type="party")
    gid = ada.view()["systems"]["groups"]["groups"][0]["id"]
    ada.act("group_invite", bo.id)
    bo.act("group_join", gid)
    assert ada.act("group_leave", gid).ok
    assert bo.view()["systems"]["groups"]["groups"][0]["role"] == "leader"
    assert bo.act("group_leave", gid).ok
    assert gid not in world.kv["groups"]


def test_roles_limit_kicks_and_capacity(world, ada, bo):
    cy, dee = Player.join(world, "Cy"), Player.join(world, "Dee")
    ada.act("group_create", type="party")
    gid = ada.view()["systems"]["groups"]["groups"][0]["id"]
    for p in (bo, cy):
        ada.act("group_invite", p.id)
        assert p.act("group_join", gid).ok
    r = ada.act("group_invite", dee.id)
    assert not r.ok and r.error == "Ada's Party is full."
    r = bo.act("group_kick", cy.id, group=gid)
    assert not r.ok and r.error == "Your role can't do that."
    assert ada.act("group_kick", cy.id, group=gid).ok
    assert cy.view()["systems"]["groups"]["groups"] == []
    assert ada.act("group_role", bo.id, group=gid, role="leader").ok


def test_systems_make_groups_with_effects(world, ada, bo):
    ctx = Context(world, None)
    make = ctx.create_group("guild", ada.id, name="Lanterns")
    apply(world, make, ctx.join_group(make.id, bo.id))
    g = Context(world, None).group(make.id)
    assert g.members == {ada.id: "master", bo.id: "member"}
    assert [x.name for x in Context(world, None).groups(bo.id, "guild")] == ["Lanterns"]
    assert not ada.offers("group_create") or all(
        a["args"]["type"] != "guild" for a in ada.offers("group_create")
    )


def test_groups_survive_a_restart(clock, tmp_path):
    store = SqliteStore(tmp_path / "w.db")
    w = make_world(systems(), DATA, clock=clock, store=store)
    ada = Player.join(w, "Ada")
    ada.act("group_create", type="party")
    w2 = make_world(systems(), DATA, clock=clock, store=store)
    assert Context(w2, None).groups(ada.id)[0].name == "Ada's Party"


# ----- trades ----------------------------------------------------------------------
def test_trade_swaps_after_both_confirm(world, ada, bo):
    apply(world, fx.Give(bo.id, "bag", "coin", 7))
    assert offer(ada, "trade", bo.id)["label"] == "Trade with Bo"
    assert ada.act("trade", bo.id).ok
    assert "Ada wants to trade with you." in bo.texts("notice")
    assert ada.act("trade_offer", items={"potion": 1}).ok
    assert bo.act("trade_offer", items={"coin": 5}).ok
    assert ada.act("trade_confirm").ok
    assert bo.view()["systems"]["trade"]["them"]["ok"]
    assert ada.act("trade_offer", items={"potion": 1}).ok  # a change clears both confirms
    assert not bo.view()["systems"]["trade"]["them"]["ok"]
    ada.act("trade_confirm")
    assert bo.act("trade_confirm").ok
    assert ada.entity.containers["bag"] == {"coin": 5}
    assert bo.entity.containers["bag"] == {"potion": 2, "coin": 2}
    assert "trade" not in ada.view()["systems"]
    assert "Trade with Bo done." in ada.texts("notice")


def test_trade_rules(world, ada, bo):
    r = ada.act("trade_offer", items={"potion": 1})
    assert not r.ok and r.error == "You are not trading."
    ada.act("trade", bo.id)
    assert not ada.act("trade_offer", items={"potion": 5}).ok
    assert not Player.join(world, "Cy").act("trade", bo.id).ok  # Bo is busy
    bo.act("go", "gate")  # walking away ends it
    assert "trade" not in ada.view()["systems"]
    assert "The trade with Bo is off." in ada.texts("notice")


# ----- shops ----------------------------------------------------------------------------
def test_buy_and_sell_with_stock(world, ada, clock):
    apply(world, fx.Move(ada.id, "store"), fx.Give(ada.id, "bag", "coin", 25))
    labels = [a["label"] for a in ada.offers("buy")]
    assert labels == ["Buy Potion (10 Coin)", "Buy Herb (1 Coin)"]
    assert ada.type("buy potion").ok and ada.act("buy", "potion").ok
    assert ada.entity.containers["bag"] == {"potion": 3, "coin": 5}
    r = ada.act("buy", "herb", qty=6)
    assert not r.ok and r.error == "You need 6 Coin."
    apply(world, fx.Give(ada.id, "bag", "coin", 20))
    r = ada.act("buy", "potion")
    assert not r.ok and r.error == "Potion is sold out."
    assert ada.view()["systems"]["shop"]["sells"]["potion"]["stock"] == 0
    clock.advance(601)
    assert ada.act("buy", "potion").ok  # restocked
    assert not ada.offers("sell")
    apply(world, fx.Give(ada.id, "bag", "pelt", 2))
    assert offer(ada, "sell")["label"] == "Sell Pelt (3 Coin)"
    assert ada.act("sell", "pelt", qty=2).ok
    assert ada.entity.containers["bag"]["coin"] == 21 + 5  # + the first-pelt trigger


def test_no_shop_buttons_elsewhere(ada):
    assert not ada.offers("buy") and "shop" not in ada.view()["systems"]


# ----- NPCs ------------------------------------------------------------------------------
def test_curated_npc_walks_through_the_pipeline(world, clock, ada):
    walker = world.get(npc_id("walker"))
    assert walker.location == "glade" and walker.kind == "npc"
    seen = []
    world.handlers["entity.moved"].append(lambda ctx, ev: seen.append(ev.data))
    run_for(world, clock, 11, step=0.5)
    assert seen and seen[0] == {"from": "glade", "to": "woods"}
    run_for(world, clock, 5, step=0.5)
    assert world.get(npc_id("walker")).location in ("glade", "woods")


def test_npc_respawns_after_despawn(world, clock):
    apply(world, fx.Despawn(npc_id("walker")))
    assert not world.exists(npc_id("walker"))
    run_for(world, clock, 61, step=1.0)
    assert world.get(npc_id("walker")).name == "Walker"


def test_npcs_in_data_are_spawned_once(clock, tmp_path):
    store = SqliteStore(tmp_path / "w.db")
    w = make_world(systems(), DATA, clock=clock, store=store)
    apply(w, fx.Move(npc_id("walker"), "woods"))
    w2 = make_world(systems(), DATA, clock=clock, store=store)
    assert w2.get(npc_id("walker")).location == "woods"


# ----- ledgers -------------------------------------------------------------------------------
def test_ledger_is_conserved(world, ada, bo):
    ctx = Context(world, None)
    apply(world, ctx.draw("spirit", ada, 60))
    assert ctx.held("spirit", ada) == 60 and ctx.free("spirit") == 40
    apply(world, ctx.draw("spirit", bo, 100, partial=True))
    assert ctx.held("spirit", bo) == 40 and ctx.free("spirit") == 0
    uow = UnitOfWork(world)
    try:
        world.apply(uow, [Draw("spirit", ada.id, 1)])
        raise AssertionError("drew from an empty pool")
    except fx.EffectError as e:
        assert e.key == "ledger.empty"
    apply(world, ctx.shift("spirit", bo, ada, 10), ctx.release("spirit", ada, 20))
    assert ctx.held("spirit", ada) == 50 and ctx.held("spirit", bo) == 30
    assert ctx.free("spirit") == 20


def test_despawn_returns_holdings(world):
    ctx = Context(world, None)
    apply(world, ctx.draw("spirit", npc_id("walker"), 30))
    apply(world, ctx.despawn(npc_id("walker")))
    assert ctx.free("spirit") == 100


# ----- runtime locations ------------------------------------------------------------------------
def test_open_location_move_in_and_sweep(world, ada, clock):
    ctx = Context(world, None)
    room = ctx.open_location("cellar", name="Ada's Cellar", return_to="square")
    apply(world, room, ctx.move(ada.id, room.id))
    scene = ada.view()["scene"]
    assert scene["id"] == room.id and scene["name"] == "Ada's Cellar"
    assert scene["art"] == "cellar" and scene["exits"] == [
        {"id": "square", "name": "Market Square"}
    ]
    clock.advance(60)
    world.tick()
    assert room.id in world.locations  # someone is online inside
    world.disconnect(ada.id)
    world.tick()
    assert room.id not in world.locations
    assert ada.entity.location == "square"


def test_runtime_locations_survive_a_restart(clock, tmp_path):
    store = SqliteStore(tmp_path / "w.db")
    w = make_world(systems(), DATA, clock=clock, store=store)
    ada = Player.join(w, "Ada")
    ctx = Context(w, None)
    room = ctx.open_location("cellar", ephemeral=False)
    apply(w, room, ctx.move(ada.id, room.id))
    w2 = make_world(systems(), DATA, clock=clock, store=store)
    assert w2.get(ada.id).location == room.id
    apply(w2, fx.CloseLocation(room.id))
    assert w2.get(ada.id).location == "square"
    w3 = make_world(systems(), DATA, clock=clock, store=store)
    assert room.id not in w3.locations


def test_only_templates_open(world):
    uow = UnitOfWork(world)
    try:
        world.apply(uow, [fx.OpenLocation("square", "square~1")])
        raise AssertionError("opened a non-template")
    except fx.EffectError:
        pass


# ----- triggers -------------------------------------------------------------------------------------
def test_triggers_chain_and_fire_once(world, ada):
    apply(world, fx.Give(ada.id, "haul", "pelt", 1))
    marks = ada.entity.get(Marks)
    assert marks.counters == {"pelts": 1}
    assert "trapper" in marks.flags and "trigger:first_pelt" in marks.flags
    assert ada.entity.journal[-1] == "Ada takes a first pelt."
    assert ada.entity.count("coin") == 5
    apply(world, fx.Give(ada.id, "haul", "pelt", 1))
    assert ada.entity.get(Marks).counters == {"pelts": 1} and ada.entity.count("coin") == 5
