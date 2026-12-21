# Kits

Kits are optional systems in `axis_mundial.kits`, built only on the public
core API. List the ones you want; their data tables are errors if you don't.
Flow and heatcraft run as [instances](instances.md).

## Explore (`axis_mundial.kits.explore`)

An `explore` action, offered where a location has an `explore` tag naming a
table.

```toml
[explore_tables.woods]
entries = [
  { weight = 3, kind = "gather", item = "herb", qty = [1, 2] },
  { weight = 1, kind = "event", event = "encounter", data = { enemy = "wolf" } },
  { weight = 1, kind = "text", text = "Only wind in the trees." },
]

[locations.woods]
tags = { explore = "woods" }

[settings.explore]
container = "haul"         # where gathered items go
costs = { stamina = 5 }    # resource costs per explore
label = "Explore"
```

`gather` gives items and journals `explore.found`; `event` emits the named
event with `location` and `data` for your systems to handle; `text` journals
its text. The resolver replies `{"kind", ...}` to the client.

## Loot (`axis_mundial.kits.loot`)

`LootKit` declares `[loot_tables.<id>]`; the `Loot(entity, table, container)`
effect rolls one (each drop independently) and journals `loot.found` or
`loot.none`. `roll(table, rng)` gives the raw result.

```toml
[loot_tables.wolf]
drops = [{ item = "pelt", chance = 0.8 }, { item = "fang", chance = 0.3, qty = [1, 2] }]
```

## Haul (`axis_mundial.kits.haul`)

What you carry is banked in safe places and lost on a bad day.

```toml
[settings.haul]
carry = "haul"            # picked-up items go here
bank = "bank"             # safe storage
safe_tag = "safe"         # entering a location with this tag banks the haul
lose_on = "entity.died"   # this event (actor = the entity) empties the haul
```

The haul is emptied before any other handler of `lose_on` runs, so a death
handler that moves the entity somewhere safe doesn't bank it first.

List both containers in `[settings.world] containers`.

## Flow (`axis_mundial.kits.flow`)

Real-time combat as an [instance](instances.md) of type `flow`: one press per
technique, a global cooldown, cast bars the opponent can read, defense
windows, statuses, and range bands. The full rules are in the module's
reference; everything a fight uses is data.

```toml
[settings.flow]
tick_seconds = 0.5
ranges = ["near", "far"]          # closest first
start_range = "far"
health = "hp"                     # the resources a fight reads and writes back
energy = "qi"
damage_scale = 0.5
starting_kit = ["strike", "parry"]
encounter_event = "encounter"     # open a fight when this event names a foe

[techniques.strike]
name = "Strike"
kind = "strike"                   # matched by defense, on_defend and baits
damage = 8
interrupts = true

[techniques.parry]
name = "Parry"
kind = "guard"
defense = { strike = 0.25 }       # damage multiplier by attack kind
on_defend = { strike = "staggered" }
active = 1.0

[statuses.staggered]
name = "Staggered"
stun = true
seconds = 1.5

[foes.wolf]
name = "Wolf"
health = 40
energy = 20
kit = ["strike"]
ai = { weights = { strike = 3 }, read = 0.4, react = [1, 2], pace = 0.7 }
```

A fight opened by `encounter_event` also journals `flow.encounter` ("A {foe}
blocks your path!"). An entity's `Kit` remembers whether it fights on
auto-play; techniques no longer in the data are skipped.

A fight has two sides. Each can be a player, an NPC entity (pass a
`FlowBrain` controller), or a foe from `[foes.<id>]`. Open one with
`Flow.fight(ctx, entity, foe)`, with the `encounter_event` setting, or
`ctx.open_instance("flow", {"a": [ada], "b": [bo]})` for a duel. Players
press with the `use` command (`args.technique`) and toggle auto-play with
`auto` (`args.on`), which hands their seat to a `FlowBrain` with the
`auto_fill` profile.

The opponent sees a disguised technique's `disguise` in the cast bar and
events, never the real one.

When the fight closes, each member entity's health and energy are written
back, a journal line is added (`flow.won`, `flow.lost`, `flow.fled`,
`flow.escaped`), and `flow.ended` is emitted with `{"instance", "result",
"foes", "opponents", "uses"}`. A loser also gets `defeat_event`
(`entity.died` by default), which the haul kit and the game's death rules
listen to. Loot, mastery and experience are the game's: handle `flow.ended`.

To change how an entity fights (power from progression, class kits,
per-technique damage from mastery), subclass `Flow` and override
`fighter(ctx, entity, side)`. `Kit` is the component holding the techniques an
entity knows.

Outside a fight, the viewer's `systems.flow` view is `{"kit": [...], "auto":
bool}`, and `/api/content` lists every technique (name, desc, category, kind,
cost, cooldown, cast, recovery, damage, reach, move, airborne,
uninterruptible, tell) and status under `systems.flow`.

## Heatcraft (`axis_mundial.kits.heatcraft`)

A push-your-luck crafting minigame as an event-driven instance of type
`heatcraft`. The `craft` action (offered where the location has the station
tag) takes the ingredients and opens a batch. Each turn shows the next random
drift; the crafter answers `tend` with `raise`, `hold` or `lower`. Turns that
end inside the recipe's band count as good, and `yields[good]` is how many
items come out.

```toml
[settings.heatcraft]
station = "furnace"          # location tag needed to craft
fail_item = "slag"           # what a failed batch makes ("" = nothing)
output = "bag"

[recipes.tonic]
station = ""                 # optional: the station tag's value must match
ingredients = { herb = 2 }
output = "tonic"
steps = 4
band = [45, 70]
yields = [0, 0, 1, 1, 2]     # steps + 1 entries
```

An unknown mixture burns for `fail_steps` turns and always fails. A batch
left alone for `idle_seconds` is abandoned. When a batch closes,
`heatcraft.finished` is emitted with `{"recipe", "item", "qty", "good",
"steps"}`. A restart refunds the ingredients of an unfinished batch.

## Shop (`axis_mundial.kits.shop`)

NPC shops that sell and buy items for a currency item. A location names its
shop with a tag; the shop's wares, prices and stock are data, and stock is
state on the location, so it persists and restocks on a timer.

```toml
[settings.shop]
tag = "shop"
container = "bag"

[locations.store]
name = "Store"
tags = { shop = "general" }

[shops.general]
name = "General Store"
currency = "coin"
sells = { potion = { price = 10, stock = 5 }, rope = { price = 2 } }
buys = { pelt = 3 }
restock_seconds = 600
```

Players get a `buy` button per ware ("Buy Potion (10 Coin)") and a `sell`
button per item they hold that the shop buys; typed `buy potion` works, and
both take an optional `qty` arg. The shop at the viewer's location is in
`view.systems.shop`. Events: `shop.bought` and `shop.sold` (`shop`, `item`,
`qty`, `price`). Player-to-player exchange is core's [trade](social.md#trades).
