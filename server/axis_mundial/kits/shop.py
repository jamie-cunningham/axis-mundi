"""Shop kit: NPC shops that sell and buy items for a currency item.

Data:

    [settings.shop]
    tag = "shop"          # location tag naming the shop there: shop = "general"
    container = "bag"     # where bought items go, sold items and currency come from

    [shops.general]
    name = "General Store"
    currency = "coin"                    # an item
    sells = { potion = { price = 10, stock = 5 } }   # stock omitted = unlimited
    buys = { pelt = 3, fang = 2 }        # price paid per item
    restock_seconds = 600                # stock returns to full this often (0 = never)

Players get one `buy` button per item for sale and one `sell` button per
item they hold that the shop buys; typed `buy potion` and `sell pelt` work
too, with an optional `qty` arg. Stock is state on the location
(`ShopStock`), so two shops of the same kind keep separate shelves.

Events: `shop.bought` / `shop.sold` (data: `shop`, `item`, `qty`, `price`).
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..context import Context
from ..schema import Component, Definition, Ref, Settings
from ..system import Affordance, NotHere, Refuse, System, action


class ShopSettings(Settings):
    """`[settings.shop]`."""

    tag: str = "shop"
    container: str = "bag"


class Ware(BaseModel):
    """One item a shop sells."""

    price: int = Field(ge=0)
    stock: int | None = None


class ShopDef(Definition):
    """A shop, from `[shops.<id>]` (see the module docs)."""

    name: str
    currency: Ref("items")
    sells: dict[Ref("items"), Ware] = Field(default_factory=dict)
    buys: dict[Ref("items"), int] = Field(default_factory=dict)
    restock_seconds: float = 0.0


class ShopStock(Component):
    """What is left on a location's shelves, and when they were last full."""

    stock: dict[str, int] = Field(default_factory=dict)
    restocked: float = 0.0


class QtyArgs(BaseModel):
    qty: int = Field(default=1, ge=1)


class ShopView(BaseModel):
    """`view.systems.shop` where there is a shop (null elsewhere)."""

    id: str
    name: str
    currency: str
    sells: dict[str, dict]
    buys: dict[str, int]


class Shop(System):
    """Buy and sell at locations tagged with a shop (see the module docs)."""

    name = "shop"
    components = (ShopStock,)
    definitions = {"shops": ShopDef}
    settings = ShopSettings
    view_model = ShopView
    texts = {
        "shop.buy": "Buy {item} ({price} {currency})",
        "shop.sell": "Sell {item} ({price} {currency})",
        "shop.none": "There is no shop here.",
        "shop.not_sold": "They don't sell that.",
        "shop.not_bought": "They don't buy that.",
        "shop.sold_out": "{item} is sold out.",
        "shop.poor": "You need {price} {currency}.",
        "shop.bought": "You buy {qty} {item} for {price} {currency}.",
        "shop.sold": "You sell {qty} {item} for {price} {currency}.",
    }

    def validate(self, content) -> list[str]:
        shops = content.all("shops")
        tag = content.settings["shop"].tag
        return [
            f"locations.{loc.id}: tag {tag} names unknown shop {loc.tags[tag]!r}"
            for loc in content.all("locations").values()
            if tag in loc.tags and loc.tags[tag] not in shops
        ]

    # ----- reading -----------------------------------------------------------------
    def shop_at(self, ctx: Context, location_id: str) -> ShopDef | None:
        """The shop at a location, if any."""
        sid = ctx.loc(location_id).tags.get(self.config.tag)
        return self.world.content.all("shops").get(sid) if sid else None

    def _here(self, ctx: Context) -> ShopDef:
        shop = self.shop_at(ctx, ctx.actor.location)
        if shop is None:
            raise NotHere("shop.none")
        return shop

    def stock(self, ctx: Context, location_id: str, shop: ShopDef) -> dict[str, int]:
        """Current stock of limited wares at a location (restocked if due)."""
        full = {i: w.stock for i, w in shop.sells.items() if w.stock is not None}
        have = ctx.loc(location_id).get(ShopStock)
        if have is None:
            return full
        due = shop.restock_seconds and ctx.now - have.restocked >= shop.restock_seconds
        return full if due else {i: have.stock.get(i, q) for i, q in full.items()}

    def _names(self, shop: ShopDef, item: str) -> dict:
        return {
            "item": self.world.item_name(item),
            "currency": self.world.item_name(shop.currency),
        }

    # ----- actions -------------------------------------------------------------------
    @action("buy", group="shop", args=QtyArgs)
    def buy(self, ctx: Context):
        shop = self._here(ctx)
        item, qty = ctx.target, ctx.args.qty
        price = shop.sells[item].price * qty
        out = [
            ctx.take(ctx.actor, shop.currency, price, (self.config.container,)),
            ctx.give(ctx.actor, self.config.container, item, qty),
            ctx.journal(ctx.actor, "shop.bought", qty=qty, price=price, **self._names(shop, item)),
            ctx.emit("shop.bought", shop=shop.id, item=item, qty=qty, price=price),
        ]
        if shop.sells[item].stock is not None:
            loc = ctx.actor.location
            stock = self.stock(ctx, loc, shop)
            stock[item] -= qty
            have = ctx.loc(loc).get(ShopStock)
            restocked = ctx.now if have is None or self._due(ctx, have, shop) else have.restocked
            out.append(ctx.set_state(loc, ShopStock(stock=stock, restocked=restocked)))
        return out

    def _due(self, ctx: Context, have: ShopStock | None, shop: ShopDef) -> bool:
        if have is None or not shop.restock_seconds:
            return False
        return ctx.now - have.restocked >= shop.restock_seconds

    @buy.check
    def _buy_check(self, ctx: Context) -> None:
        shop = self._here(ctx)
        ware = shop.sells.get(ctx.target or "")
        if ware is None:
            raise Refuse("shop.not_sold")
        qty = ctx.args.qty
        names = self._names(shop, ctx.target)
        if ware.stock is not None and self.stock(ctx, ctx.actor.location, shop)[ctx.target] < qty:
            raise Refuse("shop.sold_out", **names)
        price = ware.price * qty
        if ctx.actor.count(shop.currency, (self.config.container,)) < price:
            raise Refuse("shop.poor", price=price, currency=names["currency"])

    @buy.affordances
    def _buy_offers(self, ctx: Context) -> list[Affordance]:
        shop = self.shop_at(ctx, ctx.actor.location)
        if shop is None:
            return []
        return [
            Affordance(
                "buy",
                ctx.text("shop.buy", price=w.price, **self._names(shop, i)),
                target=i,
            )
            for i, w in shop.sells.items()
        ]

    @action("sell", group="shop", args=QtyArgs)
    def sell(self, ctx: Context):
        shop = self._here(ctx)
        item, qty = ctx.target, ctx.args.qty
        price = shop.buys[item] * qty
        return [
            ctx.take(ctx.actor, item, qty, (self.config.container,)),
            ctx.give(ctx.actor, self.config.container, shop.currency, price),
            ctx.journal(ctx.actor, "shop.sold", qty=qty, price=price, **self._names(shop, item)),
            ctx.emit("shop.sold", shop=shop.id, item=item, qty=qty, price=price),
        ]

    @sell.check
    def _sell_check(self, ctx: Context) -> None:
        shop = self._here(ctx)
        if ctx.target not in shop.buys:
            raise Refuse("shop.not_bought")
        if ctx.actor.count(ctx.target, (self.config.container,)) < ctx.args.qty:
            raise Refuse("items.not_enough", item=self.world.item_name(ctx.target))

    @sell.affordances
    def _sell_offers(self, ctx: Context) -> list[Affordance]:
        shop = self.shop_at(ctx, ctx.actor.location)
        if shop is None:
            return []
        bag = ctx.actor.containers.get(self.config.container, {})
        return [
            Affordance(
                "sell",
                ctx.text("shop.sell", price=p, **self._names(shop, i)),
                target=i,
            )
            for i, p in shop.buys.items()
            if bag.get(i, 0) > 0
        ]

    def view(self, ctx: Context) -> dict | None:
        shop = self.shop_at(ctx, ctx.actor.location)
        if shop is None:
            return None
        stock = self.stock(ctx, ctx.actor.location, shop)
        return {
            "id": shop.id,
            "name": shop.name,
            "currency": shop.currency,
            "sells": {i: {"price": w.price, "stock": stock.get(i)} for i, w in shop.sells.items()},
            "buys": dict(shop.buys),
        }
