"""FastAPI app factory: REST for loop actions, one WebSocket for real time.

REST   /api/...   register, state, travel, explore, use, auto_fill, combat_mode,
                  craft/start, craft/tend, content. Authenticated with
                  `Authorization: Bearer <token>`.
WS     /ws?token= room chat, whispers, presence, and combat (`use` = one press).
                  When a character's last connection closes, `Game.on_offline`
                  runs (e.g. settle into an idle activity).
Static /          the built client, if `static_dir` exists (SPA fallback 200.html).

A game adds its own routes with `extend(router, deps)`:

    def extend(router: APIRouter, deps: Deps) -> None:
        @router.post("/api/meditate")
        def meditate(body: Toggle, p=Depends(deps.player), game=Depends(deps.game)):
            return game.meditate(p, body.on)
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .character import Character
from .game import Game, GameError


# ----- request bodies (module level so FastAPI can resolve the annotations) ---
class RegisterBody(BaseModel):
    name: str


class ToggleBody(BaseModel):
    on: bool


class TravelBody(BaseModel):
    to: str


class ItemBody(BaseModel):
    item: str


class CraftStartBody(BaseModel):
    ingredients: dict[str, int]


class CraftTendBody(BaseModel):
    move: str


class ModeBody(BaseModel):
    mode: str


@dataclass(frozen=True)
class Deps:
    """FastAPI dependencies a game's own routes can use."""

    game: Callable[..., Game]
    player: Callable[..., Character]


def create_app(
    make_game: Callable[[], Game] | None = None,
    *,
    game: Game | None = None,
    title: str = "Game",
    static_dir: Path | None = None,
    extend: Callable[[APIRouter, Deps], None] | None = None,
) -> FastAPI:
    """Build the app. Pass `game` (tests) or `make_game` (created at startup)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not hasattr(app.state, "game"):
            if make_game is None:
                raise RuntimeError("create_app needs game= or make_game=")
            app.state.game = make_game()
        yield

    app = FastAPI(title=title, lifespan=lifespan)
    if game is not None:
        app.state.game = game

    def get_game() -> Game:
        return app.state.game

    def current_player(
        authorization: str = Header(default=""), game: Game = Depends(get_game)
    ) -> Character:
        token = authorization.removeprefix("Bearer ").strip()
        p = game.by_token(token) if token else None
        if not p:
            raise HTTPException(401, "Unknown or missing token.")
        return p

    deps = Deps(game=get_game, player=current_player)

    @app.exception_handler(GameError)
    async def game_error(_, exc: GameError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    r = APIRouter()

    @r.get("/api/health")
    def health():
        return {"ok": True}

    @r.get("/api/content")
    def content(game: Game = Depends(get_game)):
        return game.content_view()

    @r.post("/api/register")
    async def register(body: RegisterBody, game: Game = Depends(get_game)):
        p = game.register(body.name)
        await game.hub.broadcast_presence()
        return {"token": p.token, "state": game.state(p)}

    @r.get("/api/state")
    def state(p: Character = Depends(current_player), game: Game = Depends(get_game)):
        return game.state(p)

    @r.post("/api/travel")
    async def travel(
        body: TravelBody, p: Character = Depends(current_player), game: Game = Depends(get_game)
    ):
        out = game.travel(p, body.to)
        await game.hub.broadcast_presence()
        return out

    @r.post("/api/explore")
    async def explore(p: Character = Depends(current_player), game: Game = Depends(get_game)):
        out = await game.explore(p)
        await game.hub.broadcast_presence()
        return out

    @r.post("/api/use")
    def use(body: ItemBody, p: Character = Depends(current_player), game: Game = Depends(get_game)):
        return game.use_item(p, body.item)

    @r.post("/api/auto_fill")
    def auto_fill(
        body: ToggleBody, p: Character = Depends(current_player), game: Game = Depends(get_game)
    ):
        return game.set_auto_fill(p, body.on)

    @r.post("/api/combat_mode")
    def combat_mode(
        body: ModeBody, p: Character = Depends(current_player), game: Game = Depends(get_game)
    ):
        return game.set_combat_mode(p, body.mode)

    @r.post("/api/craft/start")
    def craft_start(
        body: CraftStartBody,
        p: Character = Depends(current_player),
        game: Game = Depends(get_game),
    ):
        return game.craft_start(p, body.ingredients)

    @r.post("/api/craft/tend")
    def craft_tend(
        body: CraftTendBody,
        p: Character = Depends(current_player),
        game: Game = Depends(get_game),
    ):
        return game.craft_tend(p, body.move)

    if extend is not None:
        extend(r, deps)
    app.include_router(r)

    # ----- websocket -------------------------------------------------------
    @app.websocket("/ws")
    async def ws(websocket: WebSocket, token: str = ""):
        game: Game = app.state.game
        p = game.by_token(token)
        await websocket.accept()
        if not p:
            await websocket.close(code=4401)
            return
        await game.hub.connect(p.id, websocket)
        await websocket.send_json({"type": "state", "state": game.state(p)})
        try:
            while True:
                msg = await websocket.receive_json()
                kind = msg.get("type")
                if kind == "chat":
                    await game.chat(p, str(msg.get("text", "")))
                elif kind == "whisper":
                    await game.whisper(p, str(msg.get("to", "")), str(msg.get("text", "")))
                elif kind in ("use", "select", "commit"):
                    await game.combat_input(p, msg)
                elif kind == "ping":
                    await websocket.send_json({"type": "pong"})
        except WebSocketDisconnect:
            pass
        finally:
            await game.hub.disconnect(p.id, websocket)
            if not game.hub.is_online(p.id) and game.on_offline(p):
                await game.hub.broadcast_presence()

    # ----- client ----------------------------------------------------------
    if static_dir is not None and Path(static_dir).is_dir():
        static = Path(static_dir)
        app.mount("/_app", StaticFiles(directory=static / "_app"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = (static / path).resolve()
            if path and f.is_file() and static.resolve() in f.parents:
                return FileResponse(f)
            # SPA fallback page written by adapter-static.
            return FileResponse(static / "200.html")

    return app
