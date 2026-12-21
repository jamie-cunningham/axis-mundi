"""Systems: how a game (or a kit) plugs into the engine.

A game is a list of `System` objects. Each system declares what it adds:

    components    Component classes it stores on entities or locations
    definitions   content kinds it reads from the data files: {"items": ItemDef}
    settings      a Settings model read from [settings.<name>] in the data
    texts         default player-facing text templates, by key
    resources()   the resource pools it owns (hp, qi, mana...)
    instances     instance types it registers: {"fight": Fight}
    controllers   NPC controllers it registers: {"wander": Wander}

and decorates methods to take part in the world:

    @action(...)    something a player or NPC can do (see `ActionSpec`)
    @guard(...)     veto actions (any system's) with `Refuse`
    @on(event)      react to an event with effects
    @catch_up       credit time passing for an entity (idle, offline)
    @every(seconds) a world-level tick

Every method that changes the world returns a list of effects (or None).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel

from .schema import Component, Definition, Settings

if TYPE_CHECKING:
    from .content import Content
    from .context import Context
    from .entity import Entity
    from .instance import Controller, Instance
    from .world import World


class Refuse(Exception):
    """Refuse an action. `key` is a text key (or a plain sentence) for the player."""

    def __init__(self, key: str, **values: Any):
        super().__init__(key)
        self.key = key
        self.values = values


class NotHere(Refuse):
    """A refusal meaning "not offered here": the button is hidden, not greyed out."""


@dataclass(frozen=True)
class Requires:
    """Declarative checks core runs before an action (and to grey out buttons).

    Attributes:
        tags: location tags the actor must be standing in. `True` means the
            tag must be present and truthy; any other value must match.
        no_tags: location tags that must be absent or falsy.
        costs: resources spent by the action, checked and then paid
            automatically before the resolver's effects.
        items: items the actor must hold (in any container).
        cooldown: seconds before the same actor can use the action again.
    """

    tags: dict[str, Any] = field(default_factory=dict)
    no_tags: tuple[str, ...] = ()
    costs: dict[str, float] = field(default_factory=dict)
    items: dict[str, int] = field(default_factory=dict)
    cooldown: float = 0.0


@dataclass
class Affordance:
    """One thing a viewer can do right now: a button, a hotspot, a command."""

    action: str
    label: str
    target: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    group: str = ""
    icon: str = ""
    enabled: bool = True
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "label": self.label,
            "target": self.target,
            "args": self.args,
            "group": self.group,
            "icon": self.icon,
            "enabled": self.enabled,
            "reason": self.reason,
        }


@dataclass
class ResourceSpec:
    """A resource pool an entity can have, and who owns its rules.

    Attributes:
        name: id used in code, effects and on the wire (`hp`, `qi`, `mana`).
        label: display name.
        max: the pool's maximum, a number or `fn(entity) -> number`.
        regen: units per second recovered over time (a number or
            `fn(entity) -> number`; None = never). Core credits it on catch-up.
        start: fraction of max a new entity starts with.
        kinds: entity kinds that have this pool (empty = every kind).
    """

    name: str
    label: str
    max: float | Callable[[Entity], float]
    regen: float | Callable[[Entity], float] | None = None
    start: float = 1.0
    kinds: tuple[str, ...] = ()


Resolver = Callable[[Any, "Context"], Any]


@dataclass
class ActionSpec:
    """An action declared with `@action`. Bound to its system at registration."""

    name: str
    resolve: Resolver
    label: str
    group: str = ""
    icon: str = ""
    verbs: tuple[str, ...] = ()
    args: type[BaseModel] | None = None
    requires: Requires = field(default_factory=Requires)
    affordance: bool = True
    text_arg: str | None = None
    checks: list[Callable] = field(default_factory=list)
    affords: Callable | None = None
    parser: Callable | None = None
    system: System | None = None

    def check(self, fn: Callable) -> ActionSpec:
        """Decorator: an extra check `fn(self, ctx)` that raises `Refuse`."""
        self.checks.append(fn)
        return self

    def affordances(self, fn: Callable) -> ActionSpec:
        """Decorator: `fn(self, ctx) -> list[Affordance]` (e.g. one per exit)."""
        self.affords = fn
        return self

    def parse(self, fn: Callable) -> ActionSpec:
        """Decorator: `fn(self, ctx, rest) -> (target, args) | None` for typed commands."""
        self.parser = fn
        return self


def action(
    name: str,
    *,
    label: str | None = None,
    group: str = "",
    icon: str = "",
    verbs: tuple[str, ...] = (),
    args: type[BaseModel] | None = None,
    requires: Requires | None = None,
    affordance: bool = True,
    text_arg: str | None = None,
) -> Callable[[Resolver], ActionSpec]:
    """Declare an action. The decorated method `fn(self, ctx)` returns effects.

    Args:
        name: unique action id (on the wire and in text keys).
        label: button label (default: the name, capitalised).
        group: where clients place it (`travel`, `scene`, `menu`...).
        icon: icon key for clients.
        verbs: words that trigger it as a typed command (default: the name).
        args: a Pydantic model the client's `args` are validated against.
        requires: declarative checks and costs (see `Requires`).
        affordance: offer it as one button when it takes no target. Use
            `@spec.affordances` for per-target buttons, or False for none.
        text_arg: for typed commands, put the rest of the line in this arg.
    """

    def wrap(fn: Resolver) -> ActionSpec:
        return ActionSpec(
            name=name,
            resolve=fn,
            label=label or name.replace("_", " ").capitalize(),
            group=group,
            icon=icon,
            verbs=verbs or (name,),
            args=args,
            requires=requires or Requires(),
            affordance=affordance,
            text_arg=text_arg,
        )

    return wrap


def on(*events: str) -> Callable:
    """React to events: `fn(self, ctx, event) -> effects`. `"*"` matches all."""

    def wrap(fn: Callable) -> Callable:
        fn._axis_on = events  # type: ignore[attr-defined]
        return fn

    return wrap


def guard(*actions: str) -> Callable:
    """Veto actions by name (`"*"` = all): `fn(self, ctx)` raises `Refuse`."""

    def wrap(fn: Callable) -> Callable:
        fn._axis_guard = actions  # type: ignore[attr-defined]
        return fn

    return wrap


def catch_up(fn: Callable) -> Callable:
    """Credit time passing: `fn(self, ctx, entity, seconds) -> effects`.

    Runs before any action by the entity and before its view is built, for
    the time since it was last brought up to date (online or offline).
    """
    fn._axis_catch_up = True  # type: ignore[attr-defined]
    return fn


def every(seconds: float) -> Callable:
    """A world-level tick: `fn(self, ctx) -> effects`, about every `seconds`."""

    def wrap(fn: Callable) -> Callable:
        fn._axis_every = seconds  # type: ignore[attr-defined]
        return fn

    return wrap


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


class System:
    """Base class for game systems and kits. See the module docs."""

    name: ClassVar[str] = ""
    depends: ClassVar[tuple[str, ...]] = ()
    components: ClassVar[tuple[type[Component], ...]] = ()
    definitions: ClassVar[dict[str, type[Definition]]] = {}
    settings: ClassVar[type[Settings] | None] = None
    texts: ClassVar[dict[str, str]] = {}
    view_model: ClassVar[type[BaseModel] | None] = None  # types view() for typegen
    instances: ClassVar[dict[str, type[Instance]]] = {}
    controllers: ClassVar[dict[str, type[Controller]]] = {}

    _actions: ClassVar[list[ActionSpec]]
    _handlers: ClassVar[list[tuple[tuple[str, ...], str]]]
    _guards: ClassVar[list[tuple[tuple[str, ...], str]]]
    _catch_ups: ClassVar[list[str]]
    _every: ClassVar[list[tuple[float, str]]]

    world: World

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if "name" not in cls.__dict__:
            cls.name = _snake(cls.__name__)
        actions: dict[int, ActionSpec] = {}
        handlers, guards, catch_ups, ticks = [], [], [], []
        for klass in reversed(cls.__mro__):
            for attr, value in vars(klass).items():
                if isinstance(value, ActionSpec):
                    actions[id(value)] = value
                elif callable(value):
                    if hasattr(value, "_axis_on"):
                        handlers.append((value._axis_on, attr))
                    if hasattr(value, "_axis_guard"):
                        guards.append((value._axis_guard, attr))
                    if hasattr(value, "_axis_catch_up"):
                        catch_ups.append(attr)
                    if hasattr(value, "_axis_every"):
                        ticks.append((value._axis_every, attr))
        cls._actions = list(actions.values())
        cls._handlers = handlers
        cls._guards = guards
        cls._catch_ups = list(dict.fromkeys(catch_ups))
        cls._every = ticks

    # ----- overridable -------------------------------------------------------
    def resources(self) -> list[ResourceSpec]:
        """The resource pools this system owns."""
        return []

    def validate(self, content: Content) -> list[str]:
        """Extra content checks after loading. Return a list of problems."""
        return []

    def setup(self) -> None:
        """Called once after the world is built and content is loaded."""

    def view(self, ctx: Context) -> dict | None:
        """This system's part of an entity's view (`view["systems"][name]`)."""
        return None

    def presence(self, ctx: Context, entity: Entity) -> dict | None:
        """Fields this system adds to `entity`'s entry in others' scene views."""
        return None

    def content_view(self) -> dict | None:
        """Static data the client needs (`/api/content` under this system's name)."""
        return None

    # ----- helpers -----------------------------------------------------------
    @property
    def config(self) -> Any:
        """This system's settings (an instance of `settings`), from the data."""
        return self.world.content.settings[self.name]
