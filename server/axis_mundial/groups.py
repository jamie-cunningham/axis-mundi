"""Groups: sets of entities with roles and a chat channel.

A party, a guild and a sect are the same machinery with different rules, so
core ships the machinery and the game's data names the types:

    [group_types.party]
    name = "Party"                   # label
    roles = ["leader", "member"]     # highest first
    join_role = "member"             # role a new member gets (default: last)
    max_members = 4                  # 0 = no limit
    exclusive = true                 # at most one group of this type each
    player_created = true            # players can form one with group_create
    invite = ["leader"]              # roles that may invite (default: first)
    kick = ["leader"]                # roles that may remove (default: first)
    promote = ["leader"]             # roles that may change roles (default: first)
    chat = true                      # members can talk with group_say
    keep_empty = false               # disband when the last member leaves

Players use the core actions `group_create`, `group_invite`, `group_join`,
`group_decline`, `group_leave`, `group_kick`, `group_role` and `group_say`
(typed `g <text>`). Systems create and change groups with effects
(`ctx.create_group`, `ctx.join_group`, `ctx.leave_group`, `ctx.set_role`,
`ctx.disband`, `ctx.set_group_state`) and read them with `ctx.groups(e)` and
`ctx.group(id)`. What a role *may do* beyond inviting, removing and
promoting (spend the sect treasury, start a dungeon) is the game's rule:
check `group.role(actor)` in your own actions.

Events: `group.created` (actor = founder), `group.joined`, `group.left`
(`reason`: left, kicked or disbanded), `group.role`, `group.disbanded`; each
carries `group` and `type` in its data.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from .effects import Effect, EffectError, Message
from .events import Event
from .schema import Component, Definition, Settings
from .system import Affordance, Refuse, System, action

if TYPE_CHECKING:
    from .context import Context
    from .world import UnitOfWork


class GroupTypeDef(Definition):
    """A kind of group, from `[group_types.<id>]` (see the module docs)."""

    name: str
    roles: list[str] = Field(default_factory=lambda: ["leader", "member"], min_length=1)
    join_role: str = ""
    max_members: int = 0
    exclusive: bool = True
    player_created: bool = True
    invite: list[str] = Field(default_factory=list)
    kick: list[str] = Field(default_factory=list)
    promote: list[str] = Field(default_factory=list)
    chat: bool = True
    keep_empty: bool = False

    @property
    def top(self) -> str:
        return self.roles[0]

    @property
    def entry_role(self) -> str:
        return self.join_role or self.roles[-1]

    def may(self, role: str | None, power: str) -> bool:
        """Whether `role` may `invite`, `kick` or `promote` in this type."""
        allowed = getattr(self, power) or [self.top]
        return role is not None and role in allowed


@dataclass
class Group:
    """A group as stored: read it, change it with effects."""

    id: str
    type: str
    name: str
    members: dict[str, str] = field(default_factory=dict)  # entity -> role, join order
    invites: dict[str, dict] = field(default_factory=dict)  # entity -> {"by", "until"}
    state: dict[str, dict] = field(default_factory=dict)  # component key -> {"v", "data"}
    created: float = 0.0

    @classmethod
    def load(cls, raw: dict) -> Group:
        return cls(
            id=raw["id"],
            type=raw["type"],
            name=raw.get("name", ""),
            members=dict(raw.get("members", {})),
            invites=dict(raw.get("invites", {})),
            state=dict(raw.get("state", {})),
            created=raw.get("created", 0.0),
        )

    def role(self, entity_id: str) -> str | None:
        """The member's role, or None if not a member."""
        return self.members.get(entity_id)

    def with_role(self, role: str) -> list[str]:
        return [e for e, r in self.members.items() if r == role]

    def get(self, cls: type[Component]) -> Any:
        """The group's state component of type `cls`, or None."""
        blob = self.state.get(cls.key)
        if blob is None:
            return None
        data, v = blob.get("data", {}), blob.get("v", 1)
        if v < cls.version:
            data = cls.migrate(data, v)
        return cls.model_validate(data)


def group_types(world: Any) -> dict[str, GroupTypeDef]:
    return world.content.all("group_types")


def all_groups(state: dict) -> list[Group]:
    """Every group in the `groups` world state."""
    return [Group.load(raw) for raw in state.values()]


def groups_of(state: dict, entity_id: str, type: str | None = None) -> list[Group]:
    """The groups an entity is a member of (optionally of one type)."""
    return [
        g for g in all_groups(state) if entity_id in g.members and (type is None or g.type == type)
    ]


# ----- effects -------------------------------------------------------------------
def _raw(uow: UnitOfWork, group_id: str) -> dict:
    raw = uow.state("groups").get(group_id)
    if raw is None:
        raise EffectError("group.unknown")
    return raw


def _kind(uow: UnitOfWork, type_id: str) -> GroupTypeDef:
    t = group_types(uow.world).get(type_id)
    if t is None:
        raise EffectError("Unknown group type {type}.", type=type_id)
    return t


def _touch(uow: UnitOfWork, raw: dict, *extra: str) -> None:
    uow.touch(*raw["members"], *raw.get("invites", {}), *extra)


def _info(raw: dict, **more: Any) -> dict:
    return {"group": raw["id"], "type": raw["type"], **more}


def _check_exclusive(uow: UnitOfWork, t: GroupTypeDef, entity_id: str, skip: str) -> None:
    if not t.exclusive:
        return
    for g in groups_of(uow.state("groups"), entity_id, t.id):
        if g.id != skip:
            raise EffectError("group.already", type=t.name)


@dataclass
class CreateGroup(Effect):
    """Make a group; the `founder` (if any) joins with the highest role."""

    type: str
    name: str
    founder: str | None = None
    id: str = ""

    def apply(self, uow: UnitOfWork) -> list[Event]:
        t = _kind(uow, self.type)
        gid = self.id or f"{self.type}-{uuid.uuid4().hex[:10]}"
        groups = uow.state("groups")
        if gid in groups:
            raise EffectError("Group {id} already exists.", id=gid)
        if self.founder:
            _check_exclusive(uow, t, self.founder, gid)
        raw = {"id": gid, "type": t.id, "name": self.name, "members": {}, "invites": {}}
        raw |= {"state": {}, "created": uow.now}
        groups[gid] = raw
        events = [Event("group.created", self.founder, _info(raw))]
        if self.founder:
            events += JoinGroup(gid, self.founder, t.top).apply(uow)
        return events


@dataclass
class JoinGroup(Effect):
    """Add a member (with `role`, default the type's join role)."""

    group: str
    entity: str
    role: str | None = None

    def apply(self, uow: UnitOfWork) -> list[Event]:
        raw = _raw(uow, self.group)
        t = _kind(uow, raw["type"])
        uow.entity(self.entity)  # exists
        if self.entity in raw["members"]:
            return []
        if t.max_members and len(raw["members"]) >= t.max_members:
            raise EffectError("group.full", group=raw["name"])
        _check_exclusive(uow, t, self.entity, raw["id"])
        role = self.role or t.entry_role
        if role not in t.roles:
            raise EffectError("Unknown role {role}.", role=role)
        raw["members"][self.entity] = role
        raw["invites"].pop(self.entity, None)
        _touch(uow, raw)
        return [Event("group.joined", self.entity, _info(raw, role=role))]


@dataclass
class LeaveGroup(Effect):
    """Remove a member. The top role passes on if nobody holds it; an empty
    group is disbanded unless its type keeps empty groups."""

    group: str
    entity: str
    reason: str = "left"

    def apply(self, uow: UnitOfWork) -> list[Event]:
        raw = _raw(uow, self.group)
        t = _kind(uow, raw["type"])
        if self.entity not in raw["members"]:
            return []
        _touch(uow, raw)
        del raw["members"][self.entity]
        events = [Event("group.left", self.entity, _info(raw, reason=self.reason))]
        if not raw["members"]:
            if not t.keep_empty:
                events += DisbandGroup(raw["id"]).apply(uow)
            return events
        if t.top not in raw["members"].values():
            rank = {r: i for i, r in enumerate(t.roles)}
            heir = min(raw["members"], key=lambda e: rank.get(raw["members"][e], len(rank)))
            events += SetRole(raw["id"], heir, t.top).apply(uow)
        return events


@dataclass
class SetRole(Effect):
    """Change a member's role."""

    group: str
    entity: str
    role: str

    def apply(self, uow: UnitOfWork) -> list[Event]:
        raw = _raw(uow, self.group)
        t = _kind(uow, raw["type"])
        if self.role not in t.roles:
            raise EffectError("Unknown role {role}.", role=self.role)
        if self.entity not in raw["members"]:
            raise EffectError("group.not_member")
        if raw["members"][self.entity] == self.role:
            return []
        raw["members"][self.entity] = self.role
        _touch(uow, raw)
        return [Event("group.role", self.entity, _info(raw, role=self.role))]


@dataclass
class InviteToGroup(Effect):
    """Invite an entity; the invite lasts `seconds`."""

    group: str
    entity: str
    by: str | None = None
    seconds: float = 300.0

    def apply(self, uow: UnitOfWork) -> list[Event]:
        raw = _raw(uow, self.group)
        raw["invites"][self.entity] = {"by": self.by, "until": uow.now + self.seconds}
        _touch(uow, raw)
        return []


@dataclass
class DropInvite(Effect):
    """Withdraw or decline an invite."""

    group: str
    entity: str

    def apply(self, uow: UnitOfWork) -> list[Event]:
        raw = _raw(uow, self.group)
        if raw["invites"].pop(self.entity, None) is not None:
            _touch(uow, raw, self.entity)
        return []


@dataclass
class DisbandGroup(Effect):
    """End a group; every member leaves with reason `disbanded`."""

    group: str

    def apply(self, uow: UnitOfWork) -> list[Event]:
        raw = _raw(uow, self.group)
        _touch(uow, raw)
        events = [
            Event("group.left", e, _info(raw, reason="disbanded")) for e in list(raw["members"])
        ]
        del uow.state("groups")[raw["id"]]
        return events + [Event("group.disbanded", None, _info(raw))]


@dataclass
class SetGroupState(Effect):
    """Set (or replace) a state component on a group (a treasury, a banner)."""

    group: str
    component: Component

    def apply(self, uow: UnitOfWork) -> list[Event]:
        raw = _raw(uow, self.group)
        key = type(self.component).key
        raw["state"][key] = {
            "v": type(self.component).version,
            "data": self.component.model_dump(mode="json"),
        }
        _touch(uow, raw)
        return [Event("group.changed", None, _info(raw, component=key))]


# ----- the core system --------------------------------------------------------------
class GroupsSettings(Settings):
    """`[settings.groups]`. `invite_seconds`: how long an invite lasts;
    `name_max`: longest group name."""

    invite_seconds: float = 300.0
    name_max: int = 30


class CreateArgs(BaseModel):
    type: str
    name: str = ""


class GroupArg(BaseModel):
    group: str = ""


class RoleArgs(BaseModel):
    group: str
    role: str


class GroupSayArgs(BaseModel):
    group: str = ""
    text: str


class GroupMemberView(BaseModel):
    id: str
    name: str
    role: str
    online: bool


class GroupView(BaseModel):
    id: str
    type: str
    label: str
    name: str
    role: str
    roles: list[str]
    can: dict[str, bool]
    chat: bool
    members: list[GroupMemberView]


class GroupInviteView(BaseModel):
    group: str
    name: str
    type: str
    label: str
    by: str


class GroupsView(BaseModel):
    """`view.systems.groups`."""

    groups: list[GroupView]
    invites: list[GroupInviteView]


def _clean(text: str, n: int) -> str:
    return " ".join(str(text).split())[:n]


class Groups(System):
    """Group membership, invites, roles and group chat (see the module docs)."""

    name = "groups"
    definitions = {"group_types": GroupTypeDef}
    settings = GroupsSettings
    view_model = GroupsView
    texts = {
        "group.unknown": "There is no such group.",
        "group.default_name": "{name}'s {type}",
        "group.form": "Form a {type}",
        "group.invite": "Invite {name} to {group}",
        "group.join": "Join {group}",
        "group.decline": "Decline {group}",
        "group.leave": "Leave {group}",
        "group.already": "You are already in a {type}.",
        "group.they_already": "{name} is already in a {type}.",
        "group.full": "{group} is full.",
        "group.not_member": "They are not in that group.",
        "group.not_yours": "You are not in that group.",
        "group.cannot": "Your role can't do that.",
        "group.no_invite": "You have no invite to that group.",
        "group.not_here": "{name} isn't here.",
        "group.no_create": "You can't form that.",
        "group.none": "You are not in a group.",
        "group.invited": "{name} invites you to join {group}.",
        "group.joined": "{name} joins {group}.",
        "group.left": "{name} leaves {group}.",
        "group.kicked": "{name} is removed from {group}.",
        "group.role_set": "{name} is now {role} of {group}.",
    }

    # ----- reading -------------------------------------------------------------
    def _state(self, ctx: Context) -> dict:
        return ctx.state("groups")

    def _group(self, ctx: Context, gid: str) -> Group:
        raw = self._state(ctx).get(gid)
        if raw is None:
            raise Refuse("group.unknown")
        return Group.load(raw)

    def _type(self, g: Group) -> GroupTypeDef:
        return group_types(self.world)[g.type]

    def _mine(self, ctx: Context, gid: str, power: str | None = None) -> Group:
        """A group the actor is in, defaulting to their first one."""
        assert ctx.actor is not None
        if gid:
            g = self._group(ctx, gid)
            if ctx.actor.id not in g.members:
                raise Refuse("group.not_yours")
        else:
            mine = groups_of(self._state(ctx), ctx.actor.id)
            if power is not None:
                mine = [g for g in mine if self._type(g).may(g.role(ctx.actor.id), power)]
            if not mine:
                raise Refuse("group.none")
            g = mine[0]
        if power is not None and not self._type(g).may(g.role(ctx.actor.id), power):
            raise Refuse("group.cannot")
        return g

    def _line(self, g: Group, key: str, **values: Any) -> Message:
        text = self.world.text(key, group=g.name, **values)
        payload = {"type": "message", "kind": "group", "name": "", "text": text}
        return Message(payload | {"group": g.id, "group_name": g.name}, to=tuple(g.members))

    def _live_invite(self, ctx: Context, g: Group, eid: str) -> bool:
        inv = g.invites.get(eid)
        return inv is not None and inv.get("until", 0) > ctx.now

    def _name(self, eid: str) -> str:
        try:
            return self.world.get(eid).name
        except KeyError:
            return "?"

    # ----- actions ----------------------------------------------------------------
    @action("group_create", label="Form", group="group", args=CreateArgs)
    def create(self, ctx: Context):
        t = group_types(self.world)[ctx.args.type]
        name = _clean(ctx.args.name, self.config.name_max) or self.world.text(
            "group.default_name", name=ctx.actor.name, type=t.name
        )
        return [ctx.create_group(t.id, ctx.actor, name=name)]

    @create.check
    def _create_check(self, ctx: Context) -> None:
        t = group_types(self.world).get(ctx.args.type)
        if t is None or not t.player_created:
            raise Refuse("group.no_create")
        if t.exclusive and groups_of(self._state(ctx), ctx.actor.id, t.id):
            raise Refuse("group.already", type=t.name)

    @create.affordances
    def _create_offers(self, ctx: Context) -> list[Affordance]:
        mine = {g.type for g in groups_of(self._state(ctx), ctx.actor.id)}
        return [
            Affordance("group_create", ctx.text("group.form", type=t.name), args={"type": t.id})
            for t in group_types(self.world).values()
            if t.player_created and not (t.exclusive and t.id in mine)
        ]

    @action("group_invite", label="Invite", group="group", args=GroupArg)
    def invite(self, ctx: Context):
        g = self._mine(ctx, ctx.args.group, "invite")
        return [
            InviteToGroup(g.id, ctx.target, ctx.actor.id, self.config.invite_seconds),
            ctx.notice(ctx.target, "group.invited", name=ctx.actor.name, group=g.name),
        ]

    @invite.check
    def _invite_check(self, ctx: Context) -> None:
        g = self._mine(ctx, ctx.args.group, "invite")
        here = {e.id: e for e in ctx.here() if e.is_player}
        other = here.get(ctx.target or "")
        if other is None or other.id == ctx.actor.id:
            raise Refuse("group.not_here", name=ctx.target or "?")
        t = self._type(g)
        if other.id in g.members:
            raise Refuse("group.they_already", name=other.name, type=t.name)
        if t.exclusive and groups_of(self._state(ctx), other.id, t.id):
            raise Refuse("group.they_already", name=other.name, type=t.name)
        if t.max_members and len(g.members) >= t.max_members:
            raise Refuse("group.full", group=g.name)

    @invite.affordances
    def _invite_offers(self, ctx: Context) -> list[Affordance]:
        out = []
        for g in groups_of(self._state(ctx), ctx.actor.id):
            if not self._type(g).may(g.role(ctx.actor.id), "invite"):
                continue
            for o in ctx.here():
                if not o.is_player or o.id in g.members or self._live_invite(ctx, g, o.id):
                    continue
                label = ctx.text("group.invite", name=o.name, group=g.name)
                out.append(Affordance("group_invite", label, target=o.id, args={"group": g.id}))
        return out

    @action("group_join", label="Join", group="group")
    def join(self, ctx: Context):
        g = self._group(ctx, ctx.target or "")
        return [
            ctx.join_group(g.id, ctx.actor),
            self._line(g, "group.joined", name=ctx.actor.name),
        ]

    @join.check
    def _join_check(self, ctx: Context) -> None:
        g = self._group(ctx, ctx.target or "")
        if not self._live_invite(ctx, g, ctx.actor.id):
            raise Refuse("group.no_invite")
        t = self._type(g)
        if t.exclusive and groups_of(self._state(ctx), ctx.actor.id, t.id):
            raise Refuse("group.already", type=t.name)
        if t.max_members and len(g.members) >= t.max_members:
            raise Refuse("group.full", group=g.name)

    def _invited(self, ctx: Context) -> list[Group]:
        return [g for g in all_groups(self._state(ctx)) if self._live_invite(ctx, g, ctx.actor.id)]

    @join.affordances
    def _join_offers(self, ctx: Context) -> list[Affordance]:
        return [
            Affordance("group_join", ctx.text("group.join", group=g.name), target=g.id)
            for g in self._invited(ctx)
        ]

    @action("group_decline", label="Decline", group="group")
    def decline(self, ctx: Context):
        g = self._group(ctx, ctx.target or "")
        return [DropInvite(g.id, ctx.actor.id)]

    @decline.check
    def _decline_check(self, ctx: Context) -> None:
        if ctx.actor.id not in self._group(ctx, ctx.target or "").invites:
            raise Refuse("group.no_invite")

    @decline.affordances
    def _decline_offers(self, ctx: Context) -> list[Affordance]:
        return [
            Affordance("group_decline", ctx.text("group.decline", group=g.name), target=g.id)
            for g in self._invited(ctx)
        ]

    @action("group_leave", label="Leave", group="group")
    def leave(self, ctx: Context):
        g = self._mine(ctx, ctx.target or "")
        return [self._line(g, "group.left", name=ctx.actor.name), ctx.leave_group(g.id, ctx.actor)]

    @leave.affordances
    def _leave_offers(self, ctx: Context) -> list[Affordance]:
        return [
            Affordance("group_leave", ctx.text("group.leave", group=g.name), target=g.id)
            for g in groups_of(self._state(ctx), ctx.actor.id)
        ]

    @action("group_kick", label="Remove", group="group", args=GroupArg, affordance=False)
    def kick(self, ctx: Context):
        g = self._mine(ctx, ctx.args.group, "kick")
        if ctx.target not in g.members or ctx.target == ctx.actor.id:
            raise Refuse("group.not_member")
        name = self._name(ctx.target)
        return [
            self._line(g, "group.kicked", name=name),
            ctx.leave_group(g.id, ctx.target, reason="kicked"),
        ]

    @action("group_role", label="Set role", group="group", args=RoleArgs, affordance=False)
    def set_role(self, ctx: Context):
        g = self._mine(ctx, ctx.args.group, "promote")
        t = self._type(g)
        if ctx.target not in g.members:
            raise Refuse("group.not_member")
        if ctx.args.role not in t.roles:
            raise Refuse("action.bad_args")
        name = self._name(ctx.target)
        return [
            ctx.set_role(g.id, ctx.target, ctx.args.role),
            self._line(g, "group.role_set", name=name, role=ctx.args.role),
        ]

    @action(
        "group_say",
        verbs=("g", "gsay"),
        args=GroupSayArgs,
        text_arg="text",
        affordance=False,
    )
    def say(self, ctx: Context):
        mine = [g for g in groups_of(self._state(ctx), ctx.actor.id) if self._type(g).chat]
        if ctx.args.group:
            mine = [g for g in mine if g.id == ctx.args.group]
        if not mine:
            raise Refuse("group.none")
        g = mine[0]
        text = _clean(ctx.args.text, self.world.content.settings["social"].max_length)
        if not text:
            raise Refuse("chat.empty")
        payload = {"type": "message", "kind": "group", "name": ctx.actor.name, "text": text}
        payload |= {"group": g.id, "group_name": g.name}
        return [Message(payload, to=tuple(g.members))]

    # ----- view --------------------------------------------------------------------
    def view(self, ctx: Context) -> dict:
        me = ctx.actor.id
        groups = []
        for g in groups_of(self._state(ctx), me):
            t = self._type(g)
            role = g.role(me) or ""
            groups.append(
                {
                    "id": g.id,
                    "type": g.type,
                    "label": t.name,
                    "name": g.name,
                    "role": role,
                    "roles": list(t.roles),
                    "can": {p: t.may(role, p) for p in ("invite", "kick", "promote")},
                    "chat": t.chat,
                    "members": [
                        {
                            "id": e,
                            "name": self._name(e),
                            "role": r,
                            "online": e in self.world.online or not self._is_player(e),
                        }
                        for e, r in g.members.items()
                    ],
                }
            )
        invites = [
            {
                "group": g.id,
                "name": g.name,
                "type": g.type,
                "label": self._type(g).name,
                "by": self._name(g.invites[me].get("by") or ""),
            }
            for g in self._invited(ctx)
        ]
        return {"groups": groups, "invites": invites}

    def _is_player(self, eid: str) -> bool:
        try:
            return self.world.get(eid).is_player
        except KeyError:
            return False

    def validate(self, content) -> list[str]:
        problems = []
        for t in content.all("group_types").values():
            where = f"group_types.{t.id}"
            if len(set(t.roles)) != len(t.roles):
                problems.append(f"{where}: roles repeat")
            for f in ("invite", "kick", "promote"):
                for r in getattr(t, f):
                    if r not in t.roles:
                        problems.append(f"{where}.{f}: unknown role {r!r}")
            if t.join_role and t.join_role not in t.roles:
                problems.append(f"{where}.join_role: unknown role {t.join_role!r}")
        return problems
