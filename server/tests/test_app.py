"""HTTP and WebSocket transport."""

from fastapi.testclient import TestClient

from axis_mundial.app import create_app


def client(world):
    return TestClient(create_app(world, tick=False))


def register(c, name="Ada"):
    r = c.post("/api/register", json={"name": name})
    assert r.status_code == 200, r.text
    body = r.json()
    return body, {"Authorization": f"Bearer {body['token']}"}


def test_rest(world):
    c = client(world)
    assert c.get("/api/health").json()["protocol"] == 2
    content = c.get("/api/content").json()
    assert content["items"]["potion"]["name"] == "Potion"
    assert content["resources"]["hp"]["label"] == "Health"
    body, h = register(c)
    assert body["view"]["scene"]["id"] == "square"
    assert c.post("/api/register", json={"name": "ada"}).json()["detail"] == "That name is taken."
    r = c.post("/api/act", json={"action": "go", "target": "gate"}, headers=h)
    assert r.json()["ok"] and r.json()["view"]["scene"]["id"] == "gate"
    r = c.post("/api/act", json={"action": "go", "target": "moon"}, headers=h)
    assert r.status_code == 400 and r.json()["detail"] == "You can't get there from here."
    r = c.post("/api/act", json={"text": "go woods"}, headers=h)
    assert r.json()["view"]["scene"]["id"] == "woods"
    assert c.get("/api/view", headers=h).json()["scene"]["id"] == "woods"
    assert c.get("/api/view").status_code == 401
    assert c.post("/api/act", json={}, headers=h).status_code == 400


def test_websocket(world):
    c = client(world)
    a, _ = register(c, "Ada")
    b, _ = register(c, "Bo")
    with c.websocket_connect(f"/ws?token={a['token']}") as wa:
        assert wa.receive_json()["type"] == "view"
        with c.websocket_connect(f"/ws?token={b['token']}") as wb:
            assert wb.receive_json()["type"] == "view"
            seen = []
            while not any(m.get("text") == "Bo arrives." for m in seen):
                seen.append(wa.receive_json())
            wb.send_json({"type": "text", "text": "hello", "id": 7})
            got = []
            while not any(m["type"] == "result" for m in got):
                got.append(wb.receive_json())
            assert next(m for m in got if m["type"] == "result") == {
                "type": "result",
                "id": 7,
                "ok": True,
                "reply": {},
            }
            heard = []
            while not any(m.get("kind") == "chat" for m in heard):
                heard.append(wa.receive_json())
            wb.send_json({"type": "act", "action": "go", "target": "nowhere", "id": 8})
            res = wb.receive_json()
            while res["type"] != "result":
                res = wb.receive_json()
            assert res["ok"] is False and res["error"] == "You can't get there from here."
            wb.send_json({"type": "ping"})
            while wb.receive_json()["type"] != "pong":
                pass
    with c.websocket_connect("/ws?token=bad") as bad:
        import pytest
        from starlette.websockets import WebSocketDisconnect

        with pytest.raises(WebSocketDisconnect) as e:
            bad.receive_json()
        assert e.value.code == 4401


def test_instance_messages_over_the_websocket():
    from arena_game import ARENA, arena_systems

    from axis_mundial.testing import make_world

    c = client(make_world(arena_systems(), ARENA))
    a, _ = register(c, "Ada")
    with c.websocket_connect(f"/ws?token={a['token']}") as ws:
        assert ws.receive_json()["type"] == "view"
        ws.send_json({"type": "act", "action": "tally", "id": 1})
        got = []
        while not any(m["type"] == "instance" for m in got):
            got.append(ws.receive_json())
        inst = next(m for m in got if m["type"] == "instance")
        assert inst["kind"] == "tally" and inst["view"] == {"count": 0}
        assert inst["affordances"][0]["action"] == "add"
        ws.send_json({"type": "act", "action": "add", "args": {"n": 3}, "id": 2})
        got = []
        while not any(m["type"] == "instance" and m["closed"] for m in got):
            got.append(ws.receive_json())
        m = ws.receive_json()
        while m["type"] != "view" or m["view"]["instance"] is not None:
            m = ws.receive_json()  # the close commit pushes a fresh view


def test_rest_actions_push_to_websockets(world):
    c = client(world)
    a, _ = register(c, "Ada")
    b, hb = register(c, "Bo")
    with (
        c.websocket_connect(f"/ws?token={a['token']}") as wa,
        c.websocket_connect(f"/ws?token={b['token']}"),
    ):
        assert wa.receive_json()["type"] == "view"
        r = c.post("/api/act", json={"action": "go", "target": "gate"}, headers=hb)
        assert r.status_code == 200
        m = wa.receive_json()
        while m.get("text") != "Bo leaves.":
            m = wa.receive_json()
