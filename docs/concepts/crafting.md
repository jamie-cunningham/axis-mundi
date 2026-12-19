# Crafting

A small push-your-luck minigame that fits any heat-driven craft: alchemy at a
furnace, smithing at a forge, cooking at a hearth.

1. At a zone whose `features` include the `[crafting] station`, the player puts
   in ingredients (`POST /api/craft/start`). If they exactly match a recipe,
   that recipe is used. Otherwise the batch is doomed but still burns for
   `fail_steps` turns.
2. Each turn, the heat drifts by a random amount the player is **shown in
   advance** (`drift` in the batch), then they choose `raise`, `hold` or
   `lower` (`POST /api/craft/tend`).
3. A turn that ends inside the recipe's `band` counts as good. After `steps`
   turns, `yield[good_turns]` items are made. Zero yield, or an unknown mixture,
   gives `fail_item` (or nothing, if that's unset).

The server owns the batch and its randomness, so a client can't fake a
result. Your UI names the moves: xianxia-game shows raise / hold / lower as
Fan / Hold / Bank the fire.

```toml
[crafting]
station = "forge"
station_name = "a forge"
fail_item = "slag"
start_heat = 50
raise = 14
lower = -14
drift = [-10, 12]

[recipes.iron_sword]
ingredients = { iron_bar = 2, leather = 1 }
output = "iron_sword"
steps = 4
band = [55, 75]
yield = [0, 0, 1, 1, 1]
```
