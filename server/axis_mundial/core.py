"""Core's own systems: the world (locations, items, movement) and social.

These are ordinary systems built on the same API games use. Every world has
them; a game never lists them.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from . import effects as fx
from .context import Context
from .events import Event
from .groups import Groups
from .ledger import Ledgers
from .npc import Npcs
from .schema import Component, Definition, Ref, Settings
from .system import Affordance, Refuse, System, action, on
from .trade import Trade
from .triggers import Triggers


class LocationDef(Definition):
    """A scene node, from `[locations.<id>]`.

    Attributes:
        name: display name.
        desc: description shown in the scene.
        exits: locations you can go to from here.
        tags: the game's own properties (`safe = true`, `furnace = true`,
            `explore = "woods"`...). Core gives them no meaning; systems'
            `Requires(tags=...)` and handlers do.
        art: the client's art key for the scene (default: the location id).
        template: a pattern for locations made at runtime (`ctx.open_location`),
            such as a dungeon room or a camp. Runtime copies get their own
            id and state; nobody should stand in the template itself.
    """

    name: str
    desc: str = ""
    exits: list[Ref("locations")] = Field(default_factory=list)
    tags: dict[str, Any] = Field(default_factory=dict)
    art: str = ""
    template: bool = False


class ItemDef(Definition):
    """An item, from `[items.<id>]`. What an item *does* is up to the game's
    systems; `tags` holds the game's own properties for them to read. A game
    may declare a subclass of `ItemDef` under the same kind to add fields."""

    name: str
    desc: str = ""
    tags: dict[str, Any] = Field(default_factory=dict)


class WorldSettings(Settings):
    """`[settings.world]`: the engine's own settings.

    Attributes:
        start: where new characters appear (and where entities whose location
            was removed from the data are put).
        player_kind: the entity kind of player characters.
        containers: containers every player character has (e.g. `["bag"]`).
        journal_size: journal lines kept per entity.
        name_min / name_max: character name length.
        rate_burst / rate_per_second: per-player action rate limit.
        tick_seconds: how often the app runs `World.tick`.
        chat_history: chat lines kept per location.
        default_text_action: what typed text that isn't a command does.
        place_grace: seconds an ephemeral runtime location lives before it
            can be removed for having no player online in it.
    """

    start: Ref("locations")
    player_kind: str = "character"
    containers: list[str] = Field(default_factory=lambda: ["bag"])
    journal_size: int = 30
    name_min: int = 2
    name_max: int = 20
    rate_burst: int = 20
    rate_per_second: float = 8.0
    tick_seconds: float = 1.0
    chat_history: int = 40
    default_text_action: str = "say"
    place_grace: float = 30.0


class Cooldowns(Component):
    """When each action with a cooldown is ready again, per entity."""

    ready: dict[str, float] = Field(default_factory=dict)


class WorldCore(System):
    """Locations, items, movement, and the engine's default texts."""

    name = "world"
    components = (Cooldowns,)
    definitions = {"locations": LocationDef, "items": ItemDef}
    settings = WorldSettings
    texts = {
        "action.unknown": "You can't do that.",
        "action.no_actor": "You are not in the world.",
        "action.bad_args": "That doesn't make sense.",
        "action.not_here": "You can't {action} here.",
        "action.cost": "You don't have enough {resource}.",
        "action.cooldown": "Not yet: {seconds}s.",
        "action.too_fast": "Slow down.",
        "items.not_enough": "You don't have enough {item}.",
        "name.invalid": "Names are {min}-{max} letters, numbers, spaces, - _ or '.",
        "name.taken": "That name is taken.",
        "command.unknown": "Unknown command: {verb}.",
        "command.no_match": "You can't {verb} {what}.",
        "go.no_exit": "You can't get there from here.",
        "instance.busy": "Someone there is busy with something else.",
        "instance.locked": "Not now: finish what you are doing first.",
    }

    def validate(self, content) -> list[str]:
        cfg = content.settings.get("world")
        start = content.all("locations").get(cfg.start) if cfg else None
        if start is not None and start.template:
            return [f"settings.world.start: {cfg.start!r} is a template location"]
        return []

    @action("go", label="Go", group="travel", verbs=("go", "walk", "travel"), affordance=False)
    def go(self, ctx: Context):
        return [ctx.move(ctx.actor, ctx.target)]

    @go.check
    def _go_check(self, ctx: Context) -> None:
        if ctx.target not in ctx.location.exits:
            raise Refuse("go.no_exit")

    @go.affordances
    def _go_offers(self, ctx: Context) -> list[Affordance]:
        locs = self.world.locations
        return [Affordance("go", locs[x].name, target=x) for x in ctx.location.exits]


class SayArgs(BaseModel):
    text: str


class WhisperArgs(BaseModel):
    to: str
    text: str


class SocialSettings(Settings):
    """`[settings.social]`. `max_length`: longest chat line kept."""

    max_length: int = 300


def _clean(text: str, n: int) -> str:
    return " ".join(str(text).split())[:n]


class Social(System):
    """Room chat, room-scale whispers, and arrival/departure lines.

    There is no world chat: everything social is scoped to a location.
    """

    name = "social"
    settings = SocialSettings
    texts = {
        "chat.empty": "Say what?",
        "chat.nobody": "No one called {name} is here to hear you.",
        "social.arrives": "{name} arrives.",
        "social.leaves": "{name} leaves.",
        "social.fades": "{name} fades from view.",
    }

    def _line(self, kind: str, name: str, text: str, **extra: Any) -> dict:
        return {"type": "message", "kind": kind, "name": name, "text": text, **extra}

    @action("say", verbs=("say", "'"), args=SayArgs, text_arg="text", affordance=False)
    def say(self, ctx: Context):
        text = _clean(ctx.args.text, self.config.max_length)
        if not text:
            raise Refuse("chat.empty")
        line = self._line("chat", ctx.actor.name, text)
        return [fx.Message(line, location=ctx.actor.location, keep=True)]

    @action("whisper", verbs=("whisper", "w"), args=WhisperArgs, affordance=False)
    def whisper(self, ctx: Context):
        text = _clean(ctx.args.text, self.config.max_length)
        if not text:
            raise Refuse("chat.empty")
        want = " ".join(ctx.args.to.split()).lower()
        target = next(
            (
                o
                for o in ctx.here()
                if o.is_player and o.name.lower() == want and o is not ctx.actor
            ),
            None,
        )
        if target is None:
            raise Refuse("chat.nobody", name=ctx.args.to)
        line = self._line("whisper", ctx.actor.name, text, to=target.name)
        return [fx.Message(line, to=(target.id, ctx.actor.id))]

    @whisper.parse
    def _whisper_parse(self, ctx: Context, rest: str):
        names = sorted((o.name for o in ctx.here() if o.is_player), key=len, reverse=True)
        for n in names:
            if rest.lower().startswith(n.lower() + " "):
                return None, {"to": n, "text": rest[len(n) + 1 :]}
        name, _, text = rest.partition(" ")
        return None, {"to": name, "text": text}

    def _ambient(self, key: str, e, location: str) -> fx.Message:
        line = self._line("ambient", "", self.world.text(key, name=e.name))
        return fx.Message(line, location=location, exclude=(e.id,))

    @on("entity.connected")
    def _connected(self, ctx: Context, ev: Event):
        if ctx.actor is not None:
            return [self._ambient("social.arrives", ctx.actor, ctx.actor.location)]

    @on("entity.disconnected")
    def _disconnected(self, ctx: Context, ev: Event):
        if ctx.actor is not None:
            return [self._ambient("social.fades", ctx.actor, ctx.actor.location)]

    @on("entity.moved")
    def _moved(self, ctx: Context, ev: Event):
        e = ctx.actor
        if e is None or (e.is_player and e.id not in self.world.online):
            return None
        return [
            self._ambient("social.leaves", e, ev.data["from"]),
            self._ambient("social.arrives", e, ev.data["to"]),
        ]


CORE_SYSTEMS: tuple[type[System], ...] = (
    WorldCore,
    Social,
    Npcs,
    Groups,
    Trade,
    Ledgers,
    Triggers,
)
