"""Load a game's data files into plain dataclasses.

The engine reads four TOML files from the game's data folder:

    combat.toml    combat rules, statuses, actions (the technique catalog), AI
    items.toml     items and their `use` effects
    world.toml     zones (scene nodes), enemies, death/respawn rules
    crafting.toml  recipes and the heat-band crafting minigame (optional)

A game that needs more data subclasses `Content` (a frozen dataclass), loads its
own files, and passes the extra fields to `load_content(..., cls=..., extra=...)`.
Its own checks go in `validators`, which receive the finished object and return
a list of problems.

All tunable numbers live in the data files, never in code.
"""

from __future__ import annotations

import math
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, fields
from pathlib import Path

MODES = ("gcd", "beat")
RANGES = ("near", "far")


@dataclass(frozen=True)
class Action:
    """One entry in the technique catalog. `cost` / `gain` are the combat energy
    pool (each game names it: qi, mana, stamina...)."""

    id: str
    name: str
    desc: str = ""
    posture: str = ""
    kind: str = "recover"
    cost: int = 0
    gain: int = 0
    damage: int = 0
    windup: int = 0
    tell: str = ""
    interrupts: bool = False
    defense: dict[str, float] = field(default_factory=dict)
    on_defend: dict[str, str] = field(default_factory=dict)
    baits: dict[str, str] = field(default_factory=dict)
    flee_chance: float = 0.0
    category: str = "utility"
    reach: tuple[str, ...] = ("near",)
    move: str | None = None
    airborne: bool = False
    # gcd mode (seconds)
    cast: float = 0.0
    recovery: float | None = None
    cooldown: float = 0.0
    active: float = 0.0
    uninterruptible: bool = False
    fragile: bool = False
    disguise: str = ""

    @property
    def is_technique(self) -> bool:
        """Beat mode: channels for `windup` beats before release."""
        return self.windup > 0


@dataclass(frozen=True)
class Status:
    id: str
    name: str
    desc: str = ""
    damage_taken_mult: float = 1.0
    forced_pass: bool = False
    duration: int = 1  # beats
    seconds: float = 1.5  # gcd mode


@dataclass(frozen=True)
class CombatRules:
    mode: str = "gcd"  # default system: "gcd" | "beat"
    start_energy_fraction: float = 0.6
    start_range: str = "far"
    energy_name: str = "Energy"  # what the game calls the combat pool, for display
    starting_kit: tuple[str, ...] = ()  # actions every new character knows


@dataclass(frozen=True)
class BeatRules:
    default_seconds: float = 4.0
    pass_gain: int = 3


@dataclass(frozen=True)
class GcdRules:
    tick_seconds: float = 0.5
    default_recovery: float = 1.0
    buffer_seconds: float = 1.0
    energy_regen: float = 1.0
    damage_scale: float = 0.5

    def ticks(self, seconds: float) -> int:
        """Seconds -> whole ticks, rounding up (a nonzero time is at least 1 tick)."""
        if seconds <= 0:
            return 0
        return max(1, math.ceil(seconds / self.tick_seconds - 1e-9))


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    desc: str = ""
    use: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Recipe:
    id: str
    ingredients: dict[str, int]
    output: str
    steps: int
    band: tuple[int, int]
    yields: list[int]


@dataclass(frozen=True)
class CraftingRules:
    """Heat-band crafting minigame (see crafting.py)."""

    station: str = "workbench"  # zone feature needed to craft
    station_name: str = "a workbench"  # for messages
    fail_item: str = ""  # what a ruined batch produces ("" = nothing)
    fail_steps: int = 3  # turns an unknown mixture burns for
    start_heat: int = 50
    raise_: int = 14  # heat added by "raise"
    lower: int = -14  # heat removed by "lower"
    drift: tuple[int, int] = (-10, 12)

    @classmethod
    def from_toml(cls, d: dict) -> CraftingRules:
        d = dict(d)
        if "raise" in d:
            d["raise_"] = d.pop("raise")
        if "drift" in d:
            d["drift"] = tuple(d["drift"])
        return cls(**d)


@dataclass(frozen=True)
class Enemy:
    id: str
    name: str
    desc: str
    hp: int
    energy: int
    power: float
    kit: list[str]
    ai: dict
    loot: list[dict]
    beat_seconds: float = 0.0


@dataclass(frozen=True)
class Zone:
    """A scene node. Unknown keys from world.toml land in `extra`, so a game can
    give zones its own properties (e.g. a rest bonus) without the
    engine knowing about them."""

    id: str
    name: str
    risk: str
    desc: str
    exits: list[str]
    band: str = ""
    explore: list[dict] = field(default_factory=list)
    features: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)

    @property
    def safe(self) -> bool:
        return self.risk == "safe"


@dataclass(frozen=True)
class DeathRules:
    respawn: str = "start"  # zone you wake in
    respawn_hp_fraction: float = 0.3
    lose_haul: bool = True  # carried (unbanked) items are lost on a wild death


@dataclass(frozen=True)
class Content:
    """Everything the engine read from a game's data folder, validated.

    Frozen: build a new one (or restart) to change data. Games subclass it to
    add their own fields; see `load_content`.
    """

    combat: CombatRules
    beat: BeatRules
    gcd: GcdRules
    actions: dict[str, Action]
    statuses: dict[str, Status]
    items: dict[str, Item]
    zones: dict[str, Zone]
    enemies: dict[str, Enemy]
    death: DeathRules
    start_zone: str = "start"
    crafting: CraftingRules = field(default_factory=CraftingRules)
    recipes: dict[str, Recipe] = field(default_factory=dict)
    auto_fill: dict[str, dict] = field(default_factory=dict)  # mode -> AI profile
    features: tuple[str, ...] = ()  # zone features the game knows, besides the station

    @property
    def starting_kit(self) -> tuple[str, ...]:
        return self.combat.starting_kit


Validator = Callable[[Content], Iterable[str]]


def read_toml(name: str, data_dir: Path, default: dict | None = None) -> dict:
    """Read one TOML file from `data_dir`; return `default` if it is missing
    (when a default is given)."""
    path = Path(data_dir) / name
    if default is not None and not path.exists():
        return default
    with open(path, "rb") as f:
        return tomllib.load(f)


def _zone(zid: str, z: dict) -> Zone:
    known = {f.name for f in fields(Zone)} - {"id", "extra"}
    return Zone(
        id=zid,
        **{k: v for k, v in z.items() if k in known},
        extra={k: v for k, v in z.items() if k not in known},
    )


def load_content(
    data_dir: Path,
    *,
    cls: type[Content] = Content,
    extra: dict | None = None,
    validators: Iterable[Validator] = (),
) -> Content:
    """Load and validate a game's data folder.

    Args:
        data_dir: folder holding combat.toml, items.toml, world.toml and
            (optionally) crafting.toml.
        cls: a `Content` subclass to build, for games with extra data.
        extra: values for `cls`'s extra fields.
        validators: functions taking the built content and returning a list of
            problems (strings), run after the engine's own checks.

    Raises:
        ValueError: listing every problem found (unknown ids, bad values).
    """
    data_dir = Path(data_dir)
    combat = read_toml("combat.toml", data_dir)
    items = read_toml("items.toml", data_dir)
    world = read_toml("world.toml", data_dir)
    crafting = read_toml("crafting.toml", data_dir, default={})

    actions = {
        aid: Action(id=aid, **(a | {"reach": tuple(a.get("reach", ("near",)))}))
        for aid, a in combat.get("actions", {}).items()
    }
    statuses = {sid: Status(id=sid, **s) for sid, s in combat.get("statuses", {}).items()}
    rules = dict(combat.get("combat", {}))
    if "starting_kit" in rules:
        rules["starting_kit"] = tuple(rules["starting_kit"])
    recipes = {
        rid: Recipe(
            id=rid,
            ingredients=r["ingredients"],
            output=r["output"],
            steps=r["steps"],
            band=tuple(r["band"]),
            yields=r["yield"],
        )
        for rid, r in crafting.get("recipes", {}).items()
    }
    world_rules = world.get("world", {})

    content = cls(
        combat=CombatRules(**rules),
        beat=BeatRules(**combat.get("beat", {})),
        gcd=GcdRules(**combat.get("gcd", {})),
        actions=actions,
        statuses=statuses,
        items={iid: Item(id=iid, **i) for iid, i in items.items()},
        zones={zid: _zone(zid, z) for zid, z in world.get("zones", {}).items()},
        enemies={eid: Enemy(id=eid, **e) for eid, e in world.get("enemies", {}).items()},
        death=DeathRules(**world.get("death", {})),
        start_zone=world_rules.get("start", "start"),
        crafting=CraftingRules.from_toml(crafting.get("crafting", {})),
        recipes=recipes,
        auto_fill=combat.get("auto_fill", {}),
        features=tuple(world_rules.get("features", ())),
        **(extra or {}),
    )
    problems = list(validate(content))
    for v in validators:
        problems.extend(v(content))
    if problems:
        raise ValueError("Bad game data:\n  " + "\n  ".join(problems))
    return content


def validate(c: Content) -> list[str]:
    """Fail fast on typos in the data files (unknown ids)."""
    problems: list[str] = []
    for a in c.actions.values():
        for status in [*a.on_defend.values(), *a.baits.values()]:
            if status not in c.statuses:
                problems.append(f"action {a.id}: unknown status {status!r}")
        if a.disguise and a.disguise not in c.actions:
            problems.append(f"action {a.id}: unknown disguise {a.disguise!r}")
        if a.move and a.move not in RANGES:
            problems.append(f"action {a.id}: unknown move {a.move!r}")
        for r in a.reach:
            if r not in RANGES:
                problems.append(f"action {a.id}: unknown reach {r!r}")
    if c.combat.mode not in MODES:
        problems.append(f"combat.mode must be one of {MODES}")
    if c.combat.start_range not in RANGES:
        problems.append(f"combat.start_range must be one of {RANGES}")
    for mode, profile in c.auto_fill.items():
        if mode not in MODES:
            problems.append(f"auto_fill.{mode}: unknown mode")
        for aid in profile.get("weights", {}):
            if aid not in c.actions:
                problems.append(f"auto_fill.{mode}: unknown action {aid!r}")
    for e in c.enemies.values():
        for aid in e.kit:
            if aid not in c.actions:
                problems.append(f"enemy {e.id}: unknown action {aid!r}")
        for drop in e.loot:
            if drop["item"] not in c.items:
                problems.append(f"enemy {e.id}: unknown loot {drop['item']!r}")
    for z in c.zones.values():
        for ex in z.exits:
            if ex not in c.zones:
                problems.append(f"zone {z.id}: unknown exit {ex!r}")
        for ev in z.explore:
            if ev["kind"] == "encounter" and ev["enemy"] not in c.enemies:
                problems.append(f"zone {z.id}: unknown enemy {ev['enemy']!r}")
            if ev["kind"] == "gather" and ev["item"] not in c.items:
                problems.append(f"zone {z.id}: unknown item {ev['item']!r}")
        for feat in z.features:
            if feat != c.crafting.station and feat not in c.features:
                problems.append(f"zone {z.id}: unknown feature {feat!r}")
    for r in c.recipes.values():
        for iid in [*r.ingredients, r.output]:
            if iid not in c.items:
                problems.append(f"recipe {r.id}: unknown item {iid!r}")
        if len(r.yields) != r.steps + 1:
            problems.append(f"recipe {r.id}: yield needs steps+1 entries")
    if c.crafting.fail_item and c.crafting.fail_item not in c.items:
        problems.append(f"crafting.fail_item: unknown item {c.crafting.fail_item!r}")
    if c.death.respawn not in c.zones:
        problems.append(f"death.respawn: unknown zone {c.death.respawn!r}")
    if c.start_zone not in c.zones:
        problems.append(f"world.start: unknown zone {c.start_zone!r}")
    for aid in c.starting_kit:
        if aid not in c.actions:
            problems.append(f"combat.starting_kit: unknown action {aid!r}")
    return problems
