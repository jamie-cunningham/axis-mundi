"""Scene-scoped chat, room-scale whispers, presence and the offline hook,
exercised through the real WebSocket endpoint."""

from fastapi.testclient import TestClient

from axis_mundial.app import create_app


def recv(ws, pred, limit=30):
    """Read messages until one matches `pred`; fail if none does within `limit`."""
    seen = []
    for _ in range(limit):
        m = ws.receive_json()
        seen.append(m.get("type"))
        if pred(m):
            return m
    raise AssertionError(f"no matching message; saw {seen}")


def is_chat(text):
    return lambda m: m["type"] == "chat" and m["message"]["text"] == text


def join(client, name):
    r = client.post("/api/register", json={"name": name})
    assert r.status_code == 200, r.text
    tok = r.json()["token"]
    return tok, {"Authorization": f"Bearer {tok}"}


def test_chat_is_heard_only_in_the_same_scene(game):
    client = TestClient(create_app(game=game))
    ta, _ = join(client, "Ann")
    tb, hb = join(client, "Bai")
    with (
        client.websocket_connect(f"/ws?token={ta}") as a,
        client.websocket_connect(f"/ws?token={tb}") as b,
    ):
        a.send_json({"type": "chat", "text": "hello square"})
        recv(b, is_chat("hello square"))
        recv(a, is_chat("hello square"))

        # Bai walks into the workshop: Ann sees them leave.
        assert client.post("/api/travel", json={"to": "workshop"}, headers=hb).status_code == 200
        recv(a, lambda m: m["type"] == "chat" and m["message"]["text"] == "Bai leaves.")
        hist = recv(b, lambda m: m["type"] == "chat_history")
        assert hist["zone"] == "workshop"
        assert all(m["zone"] == "workshop" for m in hist["messages"])

        # Ann's square chat no longer reaches Bai; Bai's workshop chat is the next thing Bai hears.
        a.send_json({"type": "chat", "text": "anyone?"})
        recv(a, is_chat("anyone?"))
        b.send_json({"type": "chat", "text": "so quiet"})
        m = recv(b, lambda m: m["type"] == "chat")
        assert m["message"]["text"] == "so quiet"


def test_presence_lists_only_people_here(game):
    client = TestClient(create_app(game=game))
    ta, _ = join(client, "Chen")
    tb, hb = join(client, "Dai")
    with (
        client.websocket_connect(f"/ws?token={ta}") as a,
        client.websocket_connect(f"/ws?token={tb}"),
    ):
        m = recv(a, lambda m: m["type"] == "presence" and len(m["players"]) == 2)
        assert {p["name"] for p in m["players"]} == {"Chen", "Dai"}
        client.post("/api/travel", json={"to": "gate"}, headers=hb)
        m = recv(a, lambda m: m["type"] == "presence" and len(m["players"]) == 1)
        assert m["players"][0]["name"] == "Chen" and m["online"] == 2


def test_whispers_are_private_and_room_scale(game):
    client = TestClient(create_app(game=game))
    ta, _ = join(client, "Eun")
    tb, hb = join(client, "Fang")
    tc, _ = join(client, "Gao")
    with (
        client.websocket_connect(f"/ws?token={ta}") as a,
        client.websocket_connect(f"/ws?token={tb}") as b,
        client.websocket_connect(f"/ws?token={tc}") as c,
    ):
        a.send_json({"type": "whisper", "to": "fang", "text": "psst"})
        m = recv(b, lambda m: m["type"] == "chat" and m["message"]["kind"] == "whisper")
        assert m["message"]["text"] == "psst" and m["message"]["name"] == "Eun"
        recv(a, lambda m: m["type"] == "chat" and m["message"]["kind"] == "whisper")
        # Gao, in the same room, does not overhear: the next chat Gao gets is public.
        a.send_json({"type": "chat", "text": "public"})
        m = recv(c, lambda m: m["type"] == "chat" and m["message"]["kind"] != "ambient")
        assert m["message"]["text"] == "public"

        client.post("/api/travel", json={"to": "gate"}, headers=hb)
        a.send_json({"type": "whisper", "to": "Fang", "text": "still there?"})
        m = recv(a, lambda m: m["type"] == "chat" and m["message"]["kind"] == "notice")
        assert "Fang" in m["message"]["text"]


def test_closing_the_last_connection_calls_on_offline(game):
    calls = []
    game.on_offline = lambda p: calls.append(p.name) or True
    client = TestClient(create_app(game=game))
    ta, _ = join(client, "Hui")
    with (
        client.websocket_connect(f"/ws?token={ta}") as a,
        client.websocket_connect(f"/ws?token={ta}"),
    ):
        recv(a, lambda m: m["type"] == "state")
    assert calls == ["Hui"]  # once, when the last of the two closed


def test_reconnecting_replays_scene_history_with_ids(game):
    client = TestClient(create_app(game=game))
    ta, _ = join(client, "Jin")
    with client.websocket_connect(f"/ws?token={ta}") as a:
        a.send_json({"type": "chat", "text": "remember me"})
        recv(a, is_chat("remember me"))
    with client.websocket_connect(f"/ws?token={ta}") as a:
        hist = recv(a, lambda m: m["type"] == "chat_history")
        texts = [m["text"] for m in hist["messages"]]
        assert texts.count("remember me") == 1
        assert all("id" in m for m in hist["messages"])
