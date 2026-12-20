"""Explore kit: an `explore` action that rolls a weighted table.

Data:

    [explore_tables.woods]
    entries = [
      { weight = 3, kind = "gather", item = "herb", qty = [1, 2] },
      { weight = 1, kind = "event", event = "encounter", data = { enemy = "wolf" } },
      { weight = 1, kind = "text", text = "Only wind in the trees." },
    ]

    [locations.woods]
    tags = { explore = "woods" }   # which table this place uses

    [settings.explore]
    container = "bag"              # where gathered items go
    costs = { stamina = 5 }        # optional resource costs

A `gather` entry gives items and writes `explore.found` to the journal. An
`event` entry emits the named event (with `location` and the entry's `data`)
for the game's own systems to handle, e.g. starting a fight. A `text` entry
writes its text (a text key or a sentence) to the journal.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..context import Context
from ..schema import Definition, Ref, Settings
from ..system import Requires, System, action


class ExploreEntry(BaseModel):
    """One weighted outcome."""

    model_config = ConfigDict(extra="forbid")

    weight: float = 1.0
    kind: Literal["gather", "event", "text"]
    item: Ref("items") | None = None
    qty: tuple[int, int] = (1, 1)
    event: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
    text: str = ""


class ExploreTable(Definition):
    """`[explore_tables.<id>]`: the outcomes of exploring a place."""

    entries: list[ExploreEntry]


class ExploreSettings(Settings):
    """`[settings.explore]`."""

    container: str = "bag"
    costs: dict[str, float] = Field(default_factory=dict)
    label: str = "Explore"


class Explore(System):
    """Rolls the current location's explore table."""

    name = "explore"
    definitions = {"explore_tables": ExploreTable}
    settings = ExploreSettings
    texts = {
        "explore.found": "You find {qty} {item}.",
        "explore.nothing": "You find nothing.",
    }

    def validate(self, content) -> list[str]:
        problems = []
        tables = content.all("explore_tables")
        for loc in content.all("locations").values():
            t = loc.tags.get("explore")
            if t is not None and t not in tables:
                problems.append(f"locations.{loc.id}: unknown explore table {t!r}")
        for t in tables.values():
            if not t.entries:
                problems.append(f"explore_tables.{t.id}: needs at least one entry")
            for i, e in enumerate(t.entries):
                if e.kind == "gather" and not e.item:
                    problems.append(f"explore_tables.{t.id}.entries.{i}: gather needs an item")
                if e.kind == "event" and not e.event:
                    problems.append(f"explore_tables.{t.id}.entries.{i}: event needs a name")
        return problems

    def setup(self) -> None:
        spec = self.world.actions["explore"]
        spec.requires = Requires(tags={"explore": True}, costs=dict(self.config.costs))
        spec.label = self.config.label

    @action("explore", group="scene", verbs=("explore", "search"))
    def explore(self, ctx: Context):
        table = ctx.content.get("explore_tables", ctx.location.tags["explore"])
        entry = ctx.rng.choices(table.entries, weights=[e.weight for e in table.entries])[0]
        me = ctx.actor
        if entry.kind == "gather":
            qty = ctx.rng.randint(*entry.qty)
            name = ctx.world.item_name(entry.item)
            ctx.reply(kind="gather", item=entry.item, qty=qty)
            return [
                ctx.give(me, self.config.container, entry.item, qty),
                ctx.journal(me, "explore.found", qty=qty, item=name),
            ]
        if entry.kind == "event":
            ctx.reply(kind="event", event=entry.event)
            return [ctx.emit(entry.event, location=me.location, **entry.data)]
        ctx.reply(kind="text")
        return [ctx.journal(me, entry.text or "explore.nothing")]
