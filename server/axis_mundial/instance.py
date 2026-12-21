"""Instances: bounded activities with their own state and clock.

A fight, a crafting batch, a breathing exercise or a dungeon run is an
instance. The world opens one with the `OpenInstance` effect (from any action
or handler), runs it, and applies what it returns when it closes:

    open      `Instance.open(ctx)` reads the world and returns effects that
              commit with the action that opened it (pay ingredients...)
    run       members' commands go to `Instance.act`, in memory, with no store
              write; instances with `tick_seconds` also get `step()` on a
              fixed clock, after their controllers had a chance to act
    close     once `outcome` is set, `Instance.close(ctx)` returns effects
              that commit in one unit of work (resources written back, loot,
              a death event), then `instance.closed` is emitted

Seats and controllers
    Everyone who acts inside an instance has a *seat*: a string id. Member
    entities sit in seats named by their entity id; an instance may add seats
    for things that aren't entities (a foe made from a definition). Any seat
    can have a `Controller`, which core asks for a command before every step
    (or after every command, for instances without a clock). Players have no
    controller unless they turn auto-play on, so player-versus-NPC,
    player-versus-player and NPC-versus-NPC are the same code.

What core guarantees
    - an entity is in at most one instance (`instance.busy` otherwise);
    - while in one, it can only use the instance's `commands` and the world
      actions listed in `allows` (chat, by default);
    - time spent in an instance is not caught up: the instance owns it
      (unless the type sets `catch_up = True`);
    - members get `{"type": "instance", ...}` messages with the instance's
      events and their own view after every change;
    - an instance whose `outcome` a world action or handler set closes as
      soon as that action commits;
    - an instance idle for `idle_seconds` closes with outcome `"abandoned"`;
    - a restart closes open instances with outcome `"abandoned"` and calls
      the type's `recover(ctx, record)`, so a game can refund what `open`
      took. Nothing an instance did in memory survives a restart.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar

from .effects import Effect, EffectError
from .events import Event

if TYPE_CHECKING:
    from .context import Context
    from .entity import Entity
    from .system import Affordance, System
    from .world import UnitOfWork, World

_ids = itertools.count(1)

Command = tuple[str, str | None, dict[str, Any]]


class Controller:
    """Chooses what an entity does: an NPC brain, or a player's auto-play.

    One interface for both scales. Inside an instance, core calls `decide`
    for the seat before every step. Out in the world, an NPC whose `Mind`
    names a registered controller (`System.controllers = {"name": Cls}`) gets
    `think` about every `Mind.every` seconds, and what it returns goes
    through the same action pipeline a player's tap does. Core builds world
    controllers as `Cls(**mind.args)`, so give a subclass keyword arguments
    (a dataclass works) and keep per-NPC memory in components, not on the
    object.
    """

    def decide(self, inst: Instance, seat: str) -> Command | str | None:
        """In an instance: return `(command, target, args)`, a bare command
        name, or None to wait."""
        return None

    def think(self, ctx: Context, entity: Entity) -> Command | str | None:
        """In the world: return `(action, target, args)`, a bare action name,
        or None to do nothing this time. `ctx` reads the world (no actor
        changes happen until the action is submitted)."""
        return None


@dataclass
class Member:
    """An entity taking part in an instance."""

    entity: str
    side: str


@dataclass(eq=False)
class Instance:
    """Base class for instance types. Register subclasses in
    `System.instances = {"type": MyInstance}`.

    Class attributes:
        tick_seconds: run `step()` this often; None means event-driven (the
            instance changes only when someone acts). `open()` may set it
            on the instance from data.
        commands: command names members send to the instance.
        allows: world actions members may still use while inside.
        idle_seconds: close as `"abandoned"` after this long without a
            command (None = never).
        catch_up: keep crediting members' regen and `@catch_up` handlers
            while inside (for activities that run alongside idle progress,
            like a breathing exercise during meditation); members are caught
            up before each of their commands. Default: the instance owns its
            members' time.

    Attributes:
        id: unique id (`type-N`).
        type: the registered type name.
        system: the system that registered the type (read its `config`).
        members: member entities, by entity id.
        params: what the opener passed.
        controllers: seat -> controller.
        outcome: set it (e.g. `"won"`) to close the instance.
        started / last_active: world times.
        ticks: steps run so far.
    """

    tick_seconds: ClassVar[float | None] = None
    commands: ClassVar[tuple[str, ...]] = ()
    allows: ClassVar[tuple[str, ...]] = ("say", "whisper")
    idle_seconds: ClassVar[float | None] = None
    catch_up: ClassVar[bool] = False

    world: World = field(repr=False)
    system: System = field(repr=False)
    type: str
    members: dict[str, Member]
    params: dict[str, Any] = field(default_factory=dict)
    controllers: dict[str, Controller] = field(default_factory=dict)
    id: str = ""
    outcome: str | None = None
    started: float = 0.0
    last_active: float = 0.0
    ticks: int = 0
    next_tick: float = 0.0
    events: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.id:
            self.id = f"{self.type}-{next(_ids)}"

    # ----- helpers -----------------------------------------------------------
    @property
    def now(self) -> float:
        return self.world.clock()

    @property
    def config(self) -> Any:
        """The registering system's settings."""
        return self.system.config

    def text(self, key: str, **values: Any) -> str:
        return self.world.text(key, **values)

    def emit(self, type: str, **data: Any) -> None:
        """Record an instance event (sent to members with the next update)."""
        self.events.append({"type": type, "tick": self.ticks, **data})

    def side_of(self, seat: str) -> str | None:
        m = self.members.get(seat)
        return m.side if m else None

    # ----- overridable -------------------------------------------------------
    def open(self, ctx: Context) -> list[Effect] | None:
        """Set up from the world (`ctx` reads the opening unit of work).
        Returned effects commit with the action that opened the instance."""
        return None

    def act(self, seat: str, command: str, target: str | None, args: dict) -> None:
        """Handle a command from a seat. Raise `Refuse` to reject it."""

    def step(self) -> None:
        """Advance one tick (only for instances with `tick_seconds`)."""

    def view(self, viewer: str) -> dict:
        """What one member's client shows."""
        return {}

    def visible(self, viewer: str, events: list[dict]) -> list[dict]:
        """The events one member may see (hide what they shouldn't know)."""
        return events

    def affordances(self, viewer: str) -> list[Affordance]:
        """Buttons for one member (their `action` is a command name)."""
        return []

    def close(self, ctx: Context) -> list[Effect] | None:
        """Apply the result to the world once `outcome` is set."""
        return None

    @classmethod
    def recover(cls, ctx: Context, record: dict) -> list[Effect] | None:
        """After a restart: undo what `open` took. `record` holds `id`,
        `type`, `members` ({entity: side}) and `params`."""
        return None

    # ----- for core ------------------------------------------------------------
    def record(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "members": {m.entity: m.side for m in self.members.values()},
            "params": self.params,
        }

    def payload(self, viewer: str, events: list[dict], closed: bool = False) -> dict:
        return {
            "type": "instance",
            "id": self.id,
            "kind": self.type,
            "events": self.visible(viewer, events),
            "view": self.view(viewer),
            "affordances": [] if closed else [a.to_dict() for a in self.affordances(viewer)],
            "outcome": self.outcome,
            "closed": closed,
        }


class OpenInstance(Effect):
    """Effect: open an instance of a registered type.

    Args:
        type: the instance type.
        sides: side name -> member entity ids.
        params: passed to the instance (`inst.params`).
        controllers: seat -> controller, for members that aren't players.
    """

    def __init__(
        self,
        type: str,
        sides: dict[str, list[str]],
        params: dict[str, Any] | None = None,
        controllers: dict[str, Controller] | None = None,
    ):
        self.type = type
        self.sides = sides
        self.params = dict(params or {})
        self.controllers = dict(controllers or {})

    def apply(self, uow: UnitOfWork) -> list[Event]:
        world = uow.world
        reg = world.instance_types.get(self.type)
        if reg is None:
            raise EffectError("Unknown instance type {type}.", type=self.type)
        cls, system = reg
        members: dict[str, Member] = {}
        busy = {e for i in uow.opened for e in i.members}
        for side, ids in self.sides.items():
            for eid in ids:
                uow.entity(eid)  # exists
                if eid in members or eid in busy or world.instance_of(eid) is not None:
                    raise EffectError("instance.busy")
                members[eid] = Member(eid, side)
        inst = cls(
            world=world,
            system=system,
            type=self.type,
            members=members,
            params=self.params,
            controllers=self.controllers,
            started=uow.now,
            last_active=uow.now,
        )
        from .context import Context

        world.apply(uow, inst.open(Context(world, uow)))
        if inst.tick_seconds:  # open() may set it from data
            inst.next_tick = uow.now + inst.tick_seconds
        uow.opened.append(inst)
        data = {"instance": inst.id, "type": inst.type, "sides": self.sides}
        return [Event("instance.opened", eid, data) for eid in members] or [
            Event("instance.opened", None, data)
        ]
