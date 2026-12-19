# Data files

All four files live in one folder passed to `load_content`. Unknown ids
anywhere are reported at load time. Durations are seconds unless noted.

## combat.toml

### `[combat]`

| key | default | meaning |
|---|---|---|
| `mode` | `"gcd"` | default system: `"gcd"` (Flow) or `"beat"` |
| `start_energy_fraction` | `0.6` | NPCs start fights with this fraction of their max energy |
| `start_range` | `"far"` | `"near"` or `"far"` |
| `energy_name` | `"Energy"` | display name of the combat pool (sent in `/api/content`) |
| `starting_kit` | `[]` | action ids every new character knows. Old saves gain new entries automatically. |

### `[gcd]` (Flow)

| key | default | meaning |
|---|---|---|
| `tick_seconds` | `0.5` | resolution step. Durations round up to whole ticks. |
| `default_recovery` | `1.0` | global cooldown when an action sets no `recovery` |
| `buffer_seconds` | `1.0` | how long a press made while busy waits before it drops |
| `energy_regen` | `1.0` | energy per second, always on during a fight |
| `damage_scale` | `0.5` | multiplier on every hit (Flow hits land more often than beats) |

### `[beat]`

| key | default | meaning |
|---|---|---|
| `default_seconds` | `4.0` | beat window when the enemy sets no `beat_seconds` |
| `pass_gain` | `3` | energy gained by not pressing |

### `[statuses.<id>]`

| key | default | meaning |
|---|---|---|
| `name`, `desc` | | display text |
| `damage_taken_mult` | `1.0` | incoming damage multiplier while it lasts |
| `forced_pass` | `false` | can't act, and casts break |
| `seconds` | `1.5` | Flow duration |
| `duration` | `1` | Beat duration, in beats |

### `[actions.<id>]`: the technique catalog

| key | default | meaning |
|---|---|---|
| `name`, `desc` | | display text |
| `kind` | `"recover"` | `strike`, `technique`, `guard`, `feint`, `evade`, `move`, `recover` |
| `category` | `"utility"` | UI grouping: `offense`, `defense`, `movement`, `utility` |
| `cost` / `gain` | `0` | energy spent on use / gained when it resolves |
| `damage` | `0` | base damage |
| `reach` | `["near"]` | ranges it can land at |
| `move` | none | `"near"` or `"far"`: the range moves when it fires (before hits) |
| `interrupts` | `false` | its hits cancel the target's cast or channel |
| `defense` | `{}` | `{ <kind> = multiplier }` on incoming damage while its window is open |
| `on_defend` | `{}` | `{ <kind> = status }` given to an attacker of that kind you defend against |
| `baits` | `{}` | `{ <kind> = status }` given to the opponent if they answer with that kind |
| `airborne` | `false` | in the air while active (for presentation) |
| `flee_chance` | `0.0` | chance this action ends the fight (players only; NPCs never flee) |
| `cast` | `0.0` | Flow: cast-bar time before it fires |
| `recovery` | `[gcd] default_recovery` | Flow: global cooldown after it fires |
| `cooldown` | `0.0` | Flow: its own cooldown, from use |
| `active` | `0.0` | Flow: how long a defense or evade window stays open |
| `uninterruptible` | `false` | Flow: its cast ignores interrupts |
| `fragile` | `false` | Flow: any damage breaks its cast |
| `disguise` | `""` | Flow: the action a feint's cast bar shows |
| `posture` | `""` | Beat: what the opponent sees once you press it |
| `windup` | `0` | Beat: beats spent channeling before release |
| `tell` | `""` | honest text shown while it casts or channels |

### `[auto_fill.gcd]`, `[auto_fill.beat]`

AI profiles (same fields as an enemy's `ai`, below) used when a player turns
on auto-fill. Defaults are a weak, honest player.

## items.toml

```toml
[potion]
name = "Healing Potion"
desc = "Restores 40 HP."
use = { heal = 40 }       # optional: makes it usable
```

The engine applies `heal` (hp) and `energy`. Other `use` keys reach your
`Game.apply_item`.

## world.toml

### `[world]`

| key | default | meaning |
|---|---|---|
| `start` | `"start"` | zone new characters begin in |
| `features` | `[]` | zone features your game uses, besides the crafting station |

### `[death]`

| key | default | meaning |
|---|---|---|
| `respawn` | `"start"` | zone you wake in |
| `respawn_hp_fraction` | `0.3` | hp after respawn, as a fraction of max |
| `lose_haul` | `true` | carried items are lost on a death |

### `[zones.<id>]`

| key | default | meaning |
|---|---|---|
| `name`, `desc` | | display text |
| `risk` | | `"safe"` (banks haul, no danger) or `"wild"` |
| `exits` | | zone ids you can travel to |
| `band` | `""` | display label, e.g. a recommended level range |
| `features` | `[]` | what the place offers, e.g. the crafting station |
| `explore` | `[]` | weighted events (below) |
| *anything else* | | passed through as `Zone.extra` and to the client |

Explore entries: `{ weight, kind = "gather", item, qty = [min, max] }`,
`{ weight, kind = "encounter", enemy }`, or `{ weight, kind = "nothing", text }`.

### `[enemies.<id>]`

| key | meaning |
|---|---|
| `name`, `desc` | display text |
| `hp`, `energy`, `power` | pools and power |
| `kit` | action ids |
| `ai` | `weights`, `read`, `react`, `pace`, `bluff`, `commit` (see [Combat](../concepts/combat.md#ai)) |
| `loot` | `[{ item, chance, qty = [min, max] }]`, rolled into the winner's haul |
| `beat_seconds` | optional Beat window for this enemy |

## crafting.toml

### `[crafting]`

| key | default | meaning |
|---|---|---|
| `station` | `"workbench"` | the zone feature where crafting works |
| `station_name` | `"a workbench"` | for messages ("You need a workbench to craft.") |
| `fail_item` | `""` | what a ruined batch makes ("" = nothing) |
| `fail_steps` | `3` | turns an unknown mixture burns |
| `start_heat` | `50` | heat at the start (0..100) |
| `raise` / `lower` | `14` / `-14` | heat change of each move |
| `drift` | `[-10, 12]` | random drift range each turn, shown before the move |

### `[recipes.<id>]`

| key | meaning |
|---|---|
| `ingredients` | `{ item = qty }`, must match exactly |
| `output` | item id produced |
| `steps` | turns to tend |
| `band` | `[low, high]` heat that counts as a good turn |
| `yield` | items made by number of good turns, `steps + 1` entries |
