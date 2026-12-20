"""FastAPI app factory: a few REST routes and one WebSocket.

REST (authenticated with `Authorization: Bearer <token>`)

    GET  /api/health     {"ok", "version", "protocol"}
    GET  /api/content    static labels (`World.content_view`)
    POST /api/register   {"name"} -> {"token", "id", "view"}
    GET  /api/view       the caller's view
    POST /api/act        {"action", "target"?, "args"?} or {"text"} ->
                         {"ok", "error"?, "reply", "view"}; refusals are 400

WebSocket `/ws?token=`

    client -> server   {"type": "act", "action", "target"?, "args"?, "id"?}
                       {"type": "text", "text", "id"?}
                       {"type": "ping"}
    server -> client   {"type": "view", "view"}      after anything that changed it
                       {"type": "message", ...}      chat, whispers, ambient, notices
                       {"type": "instance", ...}     an instance's events and view
                       {"type": "result", "id", "ok", "error"?, "reply"}
                       {"type": "pong"}

The app also runs `World.tick` every `[settings.world] tick_seconds` and
`World.tick_instances` every 50 ms, and
serves a built client from `static_dir` if given (SPA fallback `200.html`).
A game can add routes with `extend(router, world)`.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.websockets import WebSocketDisconnect

from . import __version__
from .entity import Entity
from .system import Refuse
from .world import PROTOCOL, Commit, Result, World

INSTANCE_POLL = 0.05  # seconds between instance clock checks


class RegisterBody(BaseModel):
    name: str


class ActBody(BaseModel):
    action: str | None = None
    target: str | None = None
    args: dict[str, Any] | None = None
    text: str | None = None


class Connections:
    """Open WebSockets per player, and pushing fresh views after commits."""

    def __init__(self, world: World):
        self.world = world
        self.sockets: dict[str, set[WebSocket]] = {}
        self._dirty: set[str] = set()
        self._outbox: list[tuple[list[str], dict]] = []
        self._flushing = False
        self.loops: dict[WebSocket, asyncio.AbstractEventLoop] = {}  # each socket's loop
        world.listen(self.on_commit)

    def add(self, pid: str, ws: WebSocket) -> None:
        self.sockets.setdefault(pid, set()).add(ws)
        self.loops[ws] = asyncio.get_running_loop()

    def remove(self, pid: str, ws: WebSocket) -> None:
        socks = self.sockets.get(pid, set())
        socks.discard(ws)
        self.loops.pop(ws, None)
        if not socks:
            self.sockets.pop(pid, None)

    def on_commit(self, c: Commit) -> None:
        for m in c.messages:
            self._outbox.append((m["to"], m["payload"]))
        for pid in self.sockets:
            try:
                e = self.world.get(pid)
            except KeyError:
                continue
            if pid in c.entities or e.location in c.locations:
                self._dirty.add(pid)
        # Flush on a socket's loop (in a server, the one loop), wherever the
        # commit happened: a route, a WebSocket, the tick loop, a thread.
        loop = next(iter(self.loops.values()), None)
        if self._flushing or loop is None:
            return
        self._flushing = True
        loop.call_soon_threadsafe(lambda: asyncio.ensure_future(self.flush()))

    async def flush(self) -> None:
        try:
            while self._outbox or self._dirty:
                outbox, self._outbox = self._outbox, []
                for to, payload in outbox:
                    for pid in to:
                        await self.send(pid, payload)
                dirty, self._dirty = self._dirty, set()
                for pid in dirty:
                    if pid in self.sockets:
                        await self.send(pid, {"type": "view", "view": self.world.view(pid)})
        finally:
            self._flushing = False

    async def send(self, pid: str, msg: dict) -> None:
        here = asyncio.get_running_loop()
        for ws in list(self.sockets.get(pid, ())):
            loop = self.loops.get(ws, here)
            try:
                if loop is here:
                    await ws.send_json(msg)
                else:  # the socket lives on another loop (e.g. a test client)
                    fut = asyncio.run_coroutine_threadsafe(ws.send_json(msg), loop)
                    await asyncio.wrap_future(fut)
            except (WebSocketDisconnect, RuntimeError):
                continue  # a dead socket; its own handler cleans up


def _result(r: Result) -> dict:
    out: dict[str, Any] = {"ok": r.ok, "reply": r.reply}
    if r.error is not None:
        out["error"] = r.error
    return out


def create_app(
    world: World | Callable[[], World],
    *,
    title: str = "Game",
    static_dir: Path | None = None,
    extend: Callable[[APIRouter, World], None] | None = None,
    tick: bool = True,
) -> FastAPI:
    """Build the app for a world (or a factory called at startup).

    Args:
        world: the `World`, or a zero-argument function that builds it.
        title: OpenAPI title.
        static_dir: a built client to serve (adapter-static output).
        extend: `fn(router, world)` to add the game's own routes.
        tick: run `World.tick` and `World.tick_instances` in the background
            (off in some tests).
    """
    state: dict[str, Any] = {}

    def get_world() -> World:
        if "world" not in state:
            state["world"] = world() if callable(world) and not isinstance(world, World) else world
            state["conns"] = Connections(state["world"])
        return state["world"]

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        w = get_world()
        task = None
        if tick:

            async def loop() -> None:
                last = w.clock()
                while True:
                    await asyncio.sleep(INSTANCE_POLL)
                    w.tick_instances()
                    if w.clock() - last >= w.settings.tick_seconds:
                        last = w.clock()
                        w.tick()

            task = asyncio.create_task(loop())
        yield
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app = FastAPI(title=title, lifespan=lifespan)

    # Routes are `async def` on purpose: they run on the event loop, one at a
    # time with the WebSocket handlers, so world changes never interleave and
    # their pushes are scheduled on the loop.
    async def player(authorization: str = Header(default="")) -> Entity:
        token = authorization.removeprefix("Bearer ").strip()
        e = get_world().by_token(token) if token else None
        if e is None:
            raise HTTPException(401, "Unknown or missing token.")
        return e

    r = APIRouter()

    @r.get("/api/health")
    async def health():
        return {"ok": True, "version": __version__, "protocol": PROTOCOL}

    @r.get("/api/content")
    async def content():
        return get_world().content_view()

    @r.post("/api/register")
    async def register(body: RegisterBody):
        w = get_world()
        try:
            e = w.create_character(body.name)
        except Refuse as exc:
            raise HTTPException(400, w.text(exc.key, **exc.values)) from exc
        return {"token": e.token, "id": e.id, "view": w.view(e.id)}

    @r.get("/api/view")
    async def view(p: Entity = Depends(player)):
        return get_world().view(p.id)

    @r.post("/api/act")
    async def act(body: ActBody, p: Entity = Depends(player)):
        w = get_world()
        if body.text is not None:
            res = w.submit_text(p.id, body.text)
        elif body.action:
            res = w.submit(p.id, body.action, body.target, body.args)
        else:
            raise HTTPException(400, "Send an action or text.")
        if not res.ok:
            raise HTTPException(400, res.error or "")
        return _result(res) | {"view": w.view(p.id)}

    if extend is not None:
        extend(r, get_world())
    app.include_router(r)

    @app.websocket("/ws")
    async def ws(websocket: WebSocket, token: str = ""):
        w = get_world()
        conns: Connections = state["conns"]
        e = w.by_token(token) if token else None
        await websocket.accept()
        if e is None:
            await websocket.close(code=4401)
            return
        conns.add(e.id, websocket)
        w.connect(e.id)
        await websocket.send_json({"type": "view", "view": w.view(e.id)})
        try:
            while True:
                msg = await websocket.receive_json()
                kind = msg.get("type") if isinstance(msg, dict) else None
                if kind == "ping":
                    await websocket.send_json({"type": "pong"})
                    continue
                if kind == "act" and isinstance(msg.get("action"), str):
                    args = msg.get("args") if isinstance(msg.get("args"), dict) else None
                    target = msg.get("target") if isinstance(msg.get("target"), str) else None
                    res = w.submit(e.id, msg["action"], target, args)
                elif kind == "text":
                    res = w.submit_text(e.id, str(msg.get("text", "")))
                else:
                    continue
                await websocket.send_json({"type": "result", "id": msg.get("id"), **_result(res)})
        except WebSocketDisconnect:
            pass
        finally:
            conns.remove(e.id, websocket)
            w.disconnect(e.id)

    if static_dir is not None and Path(static_dir).is_dir():
        static = Path(static_dir)
        if (static / "_app").is_dir():
            app.mount("/_app", StaticFiles(directory=static / "_app"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = (static / path).resolve()
            if path and f.is_file() and static.resolve() in f.parents:
                return FileResponse(f)
            return FileResponse(static / "200.html")

    return app
