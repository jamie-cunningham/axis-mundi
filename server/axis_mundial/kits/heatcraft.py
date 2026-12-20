"""Heatcraft kit: combine ingredients, then keep the heat in a band.

A push-your-luck crafting minigame for any heat-driven craft: a furnace, a
forge, a hearth. The `craft` action takes the ingredients and opens an
event-driven instance (type `"heatcraft"`). Each turn the next random drift
is shown; the crafter answers `raise`, `hold` or `lower`. Every turn that
ends inside the recipe's band counts as good, and `yields[good]` decides how
many items come out. An unknown mixture burns for `fail_steps` turns and
always fails.

Data:

    [settings.heatcraft]
    station = "furnace"            # location tag needed to craft
    fail_item = "slag"             # what a failed batch makes ("" = nothing)
    output = "bag"                 # container the result goes to

    [recipes.tonic]
    station = ""                   # optional: a tag value the station must have
    ingredients = { herb = 2 }
    output = "tonic"
    steps = 4
    band = [45, 70]
    yields = [0, 0, 1, 1, 2]       # by number of good turns (steps + 1 entries)

When a batch closes, `heatcraft.finished` is emitted with `{"recipe", "item",
"qty", "good", "steps"}` (`recipe` and `item` may be null). A restart refunds
the ingredients of an unfinished batch.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator

from ..context import Context
from ..instance import Instance
from ..schema import Definition, Ref, Settings
from ..system import Affordance, Refuse, Requires, System, action

MOVES = ("raise", "hold", "lower")


class RecipeDef(Definition):
    """`[recipes.<id>]`."""

    ingredients: dict[Ref("items"), int]
    output: Ref("items")
    steps: int = Field(ge=1)
    band: tuple[int, int]
    yields: list[int]
    station: Any = ""  # if set, the station tag must have this value

    @model_validator(mode="after")
    def _shape(self) -> RecipeDef:
        if len(self.yields) != self.steps + 1:
            raise ValueError("yields needs steps + 1 entries (0..steps good turns)")
        if not 0 <= self.band[0] <= self.band[1] <= 100:
            raise ValueError("band must be two numbers within 0..100, low first")
        return self


class HeatcraftSettings(Settings):
    """`[settings.heatcraft]`."""

    station: str = "workbench"
    fail_item: Ref("items") | None = None
    fail_steps: int = 3
    unknown_band: tuple[int, int] = (40, 60)
    start_heat: int = 50
    raise_by: int = 14
    lower_by: int = 14
    drift: tuple[int, int] = (-10, 12)
    output: str = "bag"
    label: str = "Craft"
    idle_seconds: float = 900.0


class CraftArgs(BaseModel):
    ingredients: dict[str, int] = Field(default_factory=dict)


class Batch(Instance):
    """A heatcraft batch: one crafter, advanced by `tend` commands."""

    commands = ("tend",)

    def open(self, ctx: Context):
        cfg: HeatcraftSettings = self.config
        self.idle_seconds = cfg.idle_seconds
        rid = self.params.get("recipe")
        self.recipe: RecipeDef | None = ctx.content.all("recipes").get(rid) if rid else None
        self.heat = cfg.start_heat
        self.steps = self.recipe.steps if self.recipe else cfg.fail_steps
        self.step_no = 0
        self.good = 0
        self.history: list[dict] = []
        self.drift = self.world.rng.randint(*cfg.drift)

    @property
    def band(self) -> tuple[int, int]:
        return self.recipe.band if self.recipe else self.config.unknown_band

    def act(self, seat: str, command: str, target: str | None, args: dict) -> None:
        move = str(args.get("move") or target or "")
        if move not in MOVES:
            raise Refuse("heatcraft.bad_move")
        cfg: HeatcraftSettings = self.config
        delta = {"raise": cfg.raise_by, "hold": 0, "lower": -cfg.lower_by}[move]
        self.heat = max(0, min(100, self.heat + self.drift + delta))
        lo, hi = self.band
        ok = lo <= self.heat <= hi
        self.good += int(ok)
        turn = {"move": move, "drift": self.drift, "heat": self.heat, "ok": ok}
        self.history.append(turn)
        self.emit("turn", **turn)
        self.step_no += 1
        self.drift = self.world.rng.randint(*cfg.drift)
        if self.step_no >= self.steps:
            self.outcome = "done"

    def made(self) -> tuple[str, int] | None:
        if self.recipe and self.recipe.yields[self.good] > 0:
            return self.recipe.output, self.recipe.yields[self.good]
        fail = self.config.fail_item
        return (fail, 1) if fail else None

    def view(self, viewer: str) -> dict:
        return {
            "recipe": self.recipe.id if self.recipe else None,
            "heat": self.heat,
            "band": list(self.band),
            "step": self.step_no,
            "steps": self.steps,
            "good": self.good,
            "drift": self.drift,
            "history": self.history,
        }

    def affordances(self, viewer: str) -> list[Affordance]:
        return [
            Affordance("tend", self.text(f"heatcraft.{m}"), args={"move": m}, group="heatcraft")
            for m in MOVES
        ]

    def close(self, ctx: Context):
        if self.outcome != "done":
            return [ctx.journal(eid, "heatcraft.abandoned") for eid in self.members]
        cfg: HeatcraftSettings = self.config
        made = self.made()
        out = []
        for eid in self.members:
            data = {
                "recipe": self.recipe.id if self.recipe else None,
                "item": made[0] if made else None,
                "qty": made[1] if made else 0,
                "good": self.good,
                "steps": self.steps,
            }
            if made:
                item, qty = made
                out += [
                    ctx.give(eid, cfg.output, item, qty),
                    ctx.journal(eid, "heatcraft.made", qty=qty, item=self.world.item_name(item)),
                ]
            else:
                out.append(ctx.journal(eid, "heatcraft.ruined"))
            out.append(ctx.emit("heatcraft.finished", actor=eid, **data))
        return out

    @classmethod
    def recover(cls, ctx: Context, record: dict):
        out = []
        cfg: HeatcraftSettings = ctx.world.content.settings["heatcraft"]
        for eid in record.get("members", {}):
            for item, qty in record.get("params", {}).get("ingredients", {}).items():
                out.append(ctx.give(eid, cfg.output, item, qty))
        return out


class Heatcraft(System):
    """The heatcraft kit: a `craft` action at a station and the batch instance."""

    name = "heatcraft"
    definitions = {"recipes": RecipeDef}
    settings = HeatcraftSettings
    instances = {"heatcraft": Batch}
    texts = {
        "heatcraft.empty": "Add some ingredients first.",
        "heatcraft.bad_move": "Raise, hold or lower the heat.",
        "heatcraft.begin": "You begin a batch.",
        "heatcraft.made": "The batch yields {qty} {item}.",
        "heatcraft.ruined": "The batch is ruined.",
        "heatcraft.abandoned": "You abandon the batch.",
        "heatcraft.raise": "Raise",
        "heatcraft.hold": "Hold",
        "heatcraft.lower": "Lower",
    }

    def setup(self) -> None:
        spec = self.world.actions["craft"]
        spec.requires = Requires(tags={self.config.station: True})
        spec.label = self.config.label

    def match(self, ingredients: dict[str, int], station: Any) -> RecipeDef | None:
        """The recipe these exact ingredients make at this station, if any."""
        for r in self.world.content.all("recipes").values():
            if r.ingredients == ingredients and (not r.station or r.station == station):
                return r
        return None

    @action("craft", group="scene", args=CraftArgs, affordance=True)
    def craft(self, ctx: Context):
        wanted = self._wanted(ctx)
        recipe = self.match(wanted, ctx.location.tags.get(self.config.station))
        out: list[Any] = [ctx.take(ctx.actor, item, qty) for item, qty in wanted.items()]
        out.append(
            ctx.open_instance(
                "heatcraft",
                {"crafter": [ctx.actor.id]},
                recipe=recipe.id if recipe else None,
                ingredients=wanted,
            )
        )
        out.append(ctx.journal(ctx.actor, "heatcraft.begin"))
        return out

    @craft.check
    def _check(self, ctx: Context) -> None:
        for item, qty in ctx.args.ingredients.items():
            if ctx.actor.count(item) < qty:
                raise Refuse("items.not_enough", item=self.world.item_name(item))

    def _wanted(self, ctx: Context) -> dict[str, int]:
        args: CraftArgs = ctx.args
        wanted = {k: int(v) for k, v in args.ingredients.items() if int(v) > 0}
        if not wanted:
            raise Refuse("heatcraft.empty")
        return wanted

    def content_view(self) -> dict:
        cfg: HeatcraftSettings = self.config
        return {
            "station": cfg.station,
            "raise": cfg.raise_by,
            "lower": cfg.lower_by,
            "drift": list(cfg.drift),
            "start_heat": cfg.start_heat,
            "recipes": {
                rid: {"ingredients": r.ingredients, "output": r.output, "station": r.station}
                for rid, r in self.world.content.all("recipes").items()
            },
        }
