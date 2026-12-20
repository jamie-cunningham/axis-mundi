"""Room chat, whispers, arrivals: all scoped to a location."""


def test_room_chat_is_local(ada, bo, world):
    from axis_mundial.testing import Player

    cy = Player.join(world, "Cy")
    cy.act("go", "gate")
    assert ada.act("say", text="hi all").ok
    assert "hi all" in bo.texts("chat") and "hi all" not in cy.texts("chat")
    assert [m["text"] for m in bo.view()["scene"]["chat"]] == ["hi all"]
    assert not ada.act("say", text="   ").ok


def test_whispers(ada, bo, world):
    assert ada.type("w Bo meet me at the gate").ok
    assert bo.texts("whisper") == ["meet me at the gate"] == ada.texts("whisper")
    bo.act("go", "gate")
    r = ada.act("whisper", to="Bo", text="still there?")
    assert not r.ok and r.error == "No one called Bo is here to hear you."


def test_arrivals_and_departures(ada, bo, world):
    assert "Bo arrives." in ada.texts("ambient")
    bo.act("go", "gate")
    assert "Bo leaves." in ada.texts("ambient")
    world.disconnect(ada.id)
    bo.act("go", "square")
    assert "Bo arrives." not in bo.texts("ambient")  # you don't see your own arrival
