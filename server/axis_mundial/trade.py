"""Trades: two players swap items atomically, after both confirm.

    trade          (target: a player here)   open a trade with them
    trade_offer    (args: {"items": {id: qty}})  set what you give; clears both confirmations
    trade_confirm  confirm; when both have, the swap happens in one unit of work
    trade_cancel   end it without a swap

A trade is between two players in the same place, one trade each at a time.
It ends if either moves away or goes offline. Items come from and go to one
container, `[settings.trade] container` (default `bag`). Currency is just an
item, so "gold for a sword" is an ordinary trade. The swap re-checks both
offers when it runs, so nothing can be offered twice or spent in between.

Events: `trade.done` for each side (data: `trade`, `with`, `gave`, `got`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from .effects import Effect, Give
from .events import Event
from .schema import Settings
from .system import Affordance, Refuse, System, action, on

if TYPE_CHECKING:
    from .context import Context
    from .world import UnitOfWork


class TradeSettings(Settings):
    """`[settings.trade]`. `container`: where offers come from and go to;
    `enabled`: offer the trade actions at all."""

    container: str = "bag"
    enabled: bool = True


class OfferArgs(BaseModel):
    items: dict[str, int] = Field(default_factory=dict)


class TradeSideView(BaseModel):
    id: str
    name: str
    items: dict[str, int]
    ok: bool


class TradeView(BaseModel):
    """`view.systems.trade` while in a trade (null otherwise)."""

    id: str
    you: TradeSideView
    them: TradeSideView


def _find(state: dict, entity_id: str) -> dict | None:
    for t in state.values():
        if entity_id in (t["a"], t["b"]):
            return t
    return None


class _SetTrade(Effect):
    """Create, change or end a trade record (internal)."""

    def __init__(self, trade_id: str, record: dict | None):
        self.trade_id = trade_id
        self.record = record

    def apply(self, uow: UnitOfWork) -> list[Event]:
        state = uow.state("trades")
        old = state.get(self.trade_id)
        if self.record is None:
            state.pop(self.trade_id, None)
        else:
            state[self.trade_id] = self.record
        for t in (old, self.record):
            if t:
                uow.touch(t["a"], t["b"])
        return []


class _Swap(Effect):
    """Both sides' offers change hands, checked as they move (internal)."""

    def __init__(self, record: dict, container: str):
        self.record = record
        self.container = container

    def apply(self, uow: UnitOfWork) -> list[Event]:
        a, b = self.record["a"], self.record["b"]
        give = self.record["give"]
        events: list[Event] = []
        for src, dst in ((a, b), (b, a)):
            for item, qty in give.get(src, {}).items():
                events += Give(src, self.container, item, -qty).apply(uow)
                events += Give(dst, self.container, item, qty).apply(uow)
        for me, them in ((a, b), (b, a)):
            data = {
                "trade": self.record["id"],
                "with": them,
                "gave": give.get(me, {}),
                "got": give.get(them, {}),
            }
            events.append(Event("trade.done", me, data))
        return events


class Trade(System):
    """Two-player item swaps (see the module docs)."""

    name = "trade"
    settings = TradeSettings
    view_model = TradeView
    texts = {
        "trade.with": "Trade with {name}",
        "trade.busy": "{name} is already trading.",
        "trade.none": "You are not trading.",
        "trade.not_here": "They aren't here.",
        "trade.opened": "{name} wants to trade with you.",
        "trade.bad_offer": "You can't offer that.",
        "trade.empty": "Nothing is on the table.",
        "trade.done": "Trade with {name} done.",
        "trade.cancelled": "The trade with {name} is off.",
        "trade.confirm": "Confirm trade",
        "trade.cancel": "Cancel trade",
    }

    def _state(self, ctx: Context) -> dict:
        return ctx.state("trades")

    def _mine(self, ctx: Context) -> dict:
        t = _find(self._state(ctx), ctx.actor.id)
        if t is None:
            raise Refuse("trade.none")
        return t

    def _other(self, t: dict, me: str) -> str:
        return t["b"] if t["a"] == me else t["a"]

    def _name(self, eid: str) -> str:
        try:
            return self.world.get(eid).name
        except KeyError:
            return "?"

    def _end(self, ctx: Context, t: dict, notify: str | None = None) -> list[Effect]:
        out: list[Effect] = [_SetTrade(t["id"], None)]
        if notify is not None:
            for me in (t["a"], t["b"]):
                other = self._name(self._other(t, me))
                out.append(ctx.notice(me, notify, name=other))
        return out

    @action("trade", label="Trade", group="people")
    def open(self, ctx: Context):
        tid = f"trade-{ctx.rng.getrandbits(40):010x}"
        record = {
            "id": tid,
            "a": ctx.actor.id,
            "b": ctx.target,
            "give": {ctx.actor.id: {}, ctx.target: {}},
            "ok": {ctx.actor.id: False, ctx.target: False},
            "location": ctx.actor.location,
        }
        return [_SetTrade(tid, record), ctx.notice(ctx.target, "trade.opened", name=ctx.actor.name)]

    @open.check
    def _open_check(self, ctx: Context) -> None:
        if not self.config.enabled:
            raise Refuse("action.unknown")
        other = next((e for e in ctx.here() if e.id == ctx.target and e.is_player), None)
        if other is None or other.id == ctx.actor.id:
            raise Refuse("trade.not_here")
        for e in (ctx.actor, other):
            if _find(self._state(ctx), e.id) is not None:
                raise Refuse("trade.busy", name=e.name)

    @open.affordances
    def _open_offers(self, ctx: Context) -> list[Affordance]:
        if not self.config.enabled or _find(self._state(ctx), ctx.actor.id):
            return []
        return [
            Affordance("trade", ctx.text("trade.with", name=o.name), target=o.id)
            for o in ctx.here()
            if o.is_player and o.id != ctx.actor.id
        ]

    @action("trade_offer", label="Offer", group="trade", args=OfferArgs, affordance=False)
    def offer(self, ctx: Context):
        t = self._mine(ctx)
        bag = ctx.actor.containers.get(self.config.container, {})
        items = {i: int(q) for i, q in ctx.args.items.items() if int(q) > 0}
        for i, q in items.items():
            if i not in self.world.content.all("items") or bag.get(i, 0) < q:
                raise Refuse("trade.bad_offer")
        record = dict(t)
        record["give"] = dict(t["give"]) | {ctx.actor.id: items}
        record["ok"] = {t["a"]: False, t["b"]: False}
        return [_SetTrade(t["id"], record)]

    @action("trade_confirm", group="trade")
    def confirm(self, ctx: Context):
        t = self._mine(ctx)
        record = dict(t)
        record["ok"] = dict(t["ok"]) | {ctx.actor.id: True}
        if not all(record["ok"].values()):
            return [_SetTrade(t["id"], record)]
        if not any(record["give"].values()):
            raise Refuse("trade.empty")
        return [_Swap(record, self.config.container), *self._end(ctx, t, "trade.done")]

    @confirm.affordances
    def _confirm_offers(self, ctx: Context) -> list[Affordance]:
        t = _find(self._state(ctx), ctx.actor.id)
        if t is None or t["ok"].get(ctx.actor.id):
            return []
        return [Affordance("trade_confirm", ctx.text("trade.confirm"))]

    @action("trade_cancel", group="trade")
    def cancel(self, ctx: Context):
        return self._end(ctx, self._mine(ctx), "trade.cancelled")

    @cancel.affordances
    def _cancel_offers(self, ctx: Context) -> list[Affordance]:
        if _find(self._state(ctx), ctx.actor.id) is None:
            return []
        return [Affordance("trade_cancel", ctx.text("trade.cancel"))]

    @on("entity.moved", "entity.disconnected", "entity.despawned")
    def _gone(self, ctx: Context, ev: Event):
        if not ev.actor:
            return None
        t = _find(self._state(ctx), ev.actor)
        if t is None:
            return None
        return self._end(ctx, t, "trade.cancelled")

    def view(self, ctx: Context) -> dict[str, Any] | None:
        t = _find(self._state(ctx), ctx.actor.id)
        if t is None:
            return None
        me, them = ctx.actor.id, self._other(t, ctx.actor.id)

        def side(eid: str) -> dict:
            return {
                "id": eid,
                "name": self._name(eid),
                "items": t["give"].get(eid, {}),
                "ok": t["ok"].get(eid, False),
            }

        return {"id": t["id"], "you": side(me), "them": side(them)}
