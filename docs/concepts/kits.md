# Kits

Kits are optional systems in `axis_mundial.kits`, built only on the public
core API. List the ones you want; their data tables are errors if you don't.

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

List both containers in `[settings.world] containers`.

## Coming in 0.3.0

Instances (bounded activities with their own clock), and the Flow combat and
heat-band crafting kits on top of them.
