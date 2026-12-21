# Data files

A game's data folder holds `.toml` files, with any names and in any
subfolders. Every top-level table is one of:

| Table | Meaning |
|---|---|
| `[<kind>.<id>]` | A definition of a kind some system declares (`locations`, `items`, `explore_tables`...). |
| `[settings.<system>]` | One system's settings. |
| `[text]` | Text templates by key, overriding the defaults. |

Anything else is an error, as is an unknown field, a duplicate id, or a `Ref`
naming a definition that doesn't exist. See [Content as data](../concepts/content.md).

## Core

### `[settings.world]`

| Field | Default | |
|---|---|---|
| `start` | required | location where new characters appear |
| `player_kind` | `"character"` | entity kind of player characters |
| `containers` | `["bag"]` | containers every player character has |
| `journal_size` | `30` | journal lines kept per entity |
| `name_min`, `name_max` | `2`, `20` | character name length |
| `rate_burst`, `rate_per_second` | `20`, `8.0` | per-player action rate limit |
| `tick_seconds` | `1.0` | how often the app runs `World.tick` |
| `chat_history` | `40` | chat lines kept per location |
| `default_text_action` | `"say"` | what typed text that isn't a command does |
| `place_grace` | `30.0` | seconds before an empty ephemeral runtime location can be removed |

### `[settings.social]`

| Field | Default | |
|---|---|---|
| `max_length` | `300` | longest chat line kept |

### `[locations.<id>]`

| Field | Default | |
|---|---|---|
| `name` | required | display name |
| `desc` | `""` | description |
| `exits` | `[]` | location ids you can `go` to |
| `tags` | `{}` | the game's own properties; core gives them no meaning |
| `art` | `""` | client art key (default: the id) |
| `template` | `false` | a pattern for `ctx.open_location`; nobody stands in it |

### `[items.<id>]`

| Field | Default | |
|---|---|---|
| `name` | required | display name |
| `desc` | `""` | description |
| `tags` | `{}` | the game's own properties |

A game may redeclare `items` with a subclass of `ItemDef` to add typed fields.

### `[group_types.<id>]`

| Field | Default | |
|---|---|---|
| `name` | required | display name of the type ("Party") |
| `roles` | `["leader", "member"]` | roles, highest first |
| `join_role` | last role | role a new member gets |
| `max_members` | `0` | 0 = no limit |
| `exclusive` | `true` | an entity is in at most one group of this type |
| `player_created` | `true` | players can form one with `group_create` |
| `invite`, `kick`, `promote` | first role | roles that may invite, remove, change roles |
| `chat` | `true` | members can talk with `group_say` |
| `keep_empty` | `false` | keep the group when its last member leaves |

### `[settings.groups]`

| Field | Default | |
|---|---|---|
| `invite_seconds` | `300.0` | how long an invite lasts |
| `name_max` | `30` | longest group name |

### `[settings.trade]`

| Field | Default | |
|---|---|---|
| `container` | `"bag"` | where offers come from and go to |
| `enabled` | `true` | offer the trade actions at all |

### `[npcs.<id>]`

| Field | Default | |
|---|---|---|
| `name` | required | display name |
| `kind` | `"npc"` | entity kind |
| `location` | required | where it starts |
| `controller` | `""` | a controller some system registers ("" = never acts) |
| `every` | `5.0` | seconds between thoughts |
| `args` | `{}` | keyword arguments for the controller |
| `respawn` | none | seconds after a despawn before it returns (none = never) |

The NPC's entity id is `npc-<id>`.

### `[ledgers.<id>]`

| Field | Default | |
|---|---|---|
| `name` | `""` | display name (used in refusals) |
| `total` | required | the conserved amount |

### `[triggers.<id>]`

| Field | Default | |
|---|---|---|
| `on` | required | event name |
| `if` | `[]` | condition tables; all must hold |
| `then` | required | action tables, applied in order |
| `once` | `false` | fire at most once per actor |

Conditions: `data`, `location`, `tags`, `kind`, `has`, `flag`, `not_flag`,
`counter` or `resource` with `at_least` / `below`, `chance`. Actions (one verb
each): `give` (+ `qty`, `container`), `take` (+ `qty`), `journal`, `notice`,
`emit` (+ `data`), `flag`, `unflag`, `counter` (+ `add` or `set`), `move`,
`resource` (+ `delta`), `schedule` (+ `delay`, `data`). See
[`axis_mundial.triggers`](python/triggers.md).

## Kits

### `[explore_tables.<id>]` (explore)

`entries`: a list of `{weight = 1.0, kind, item?, qty = [1, 1], event?, data = {}, text?}`
where `kind` is `"gather"` (needs `item`), `"event"` (needs `event`) or `"text"`.
A location uses a table with the tag `explore = "<id>"`.

### `[settings.explore]`

| Field | Default | |
|---|---|---|
| `container` | `"bag"` | where gathered items go |
| `costs` | `{}` | resource costs per explore |
| `label` | `"Explore"` | button label |

### `[loot_tables.<id>]` (loot)

`drops`: a list of `{item, chance = 1.0, qty = [1, 1]}`, each rolled independently.

### `[settings.haul]` (haul)

| Field | Default | |
|---|---|---|
| `carry` | `"haul"` | container for what you pick up |
| `bank` | `"bank"` | safe container |
| `safe_tag` | `"safe"` | entering a location with this tag banks the haul |
| `lose_on` | `"entity.died"` | event that empties the haul |

### `[settings.flow]` (flow)

| Field | Default | |
|---|---|---|
| `tick_seconds` | `0.5` | fight resolution step |
| `default_recovery` | `1.0` | recovery (seconds) for techniques that don't set one |
| `buffer_seconds` | `1.0` | a press made while busy waits this long, then drops |
| `energy_regen` | `1.0` | energy per second during a fight |
| `damage_scale` | `1.0` | multiplies every hit |
| `ranges` | `["near", "far"]` | range bands, closest first |
| `start_range` | `""` | where fights open (default: the farthest) |
| `start_energy_fraction` | `0.6` | foes start with this share of their energy |
| `health`, `energy` | `"hp"`, `"energy"` | resources a fight reads and writes back |
| `starting_kit` | `[]` | techniques new characters know (the `Kit` component) |
| `encounter_event` | `""` | open a fight when this event fires (its `data[encounter_key]` names the foe) |
| `encounter_key` | `"foe"` | |
| `defeat_event` | `"entity.died"` | emitted for an entity that loses (`""` = none) |
| `auto_fill` | read 0.25, react [2, 3], pace 0.6 | the AI profile auto-play uses |

### `[techniques.<id>]` (flow)

| Field | Default | |
|---|---|---|
| `name` | required | |
| `desc`, `icon`, `category` | `""` | for the client |
| `kind` | `""` | the game's word for it, matched by `defense`, `on_defend`, `baits` |
| `cost`, `gain` | `0` | energy spent on start / gained when it fires |
| `damage` | `0` | |
| `reach` | the closest range | ranges it hits at |
| `move` | none | range it moves the fight to |
| `interrupts` | `false` | a hit breaks the target's cast |
| `defense` | `{}` | attack kind -> damage multiplier while `active` |
| `on_defend` | `{}` | attack kind -> status put on the attacker |
| `baits` | `{}` | defense kind -> status put on a defender who bites |
| `flee_chance` | `0` | chance to end the fight when it fires |
| `airborne` | `false` | shown while `active` |
| `cast` | `0` | seconds before it fires (a readable cast bar) |
| `recovery` | `default_recovery` | seconds busy after it starts (plus `cast`) |
| `cooldown` | `0` | |
| `active` | `0` | seconds its defense window stays open |
| `uninterruptible`, `fragile` | `false` | can't be broken / any hit breaks it |
| `disguise` | none | technique the opponent sees in the cast bar |
| `tell` | `""` | text shown with the cast bar |

### `[statuses.<id>]` (flow)

`name`, `desc = ""`, `damage_taken_mult = 1.0`, `stun = false` (can't act;
breaks casts), `seconds = 1.5`.

### `[foes.<id>]` (flow)

`name`, `desc = ""`, `art = ""`, `health`, `energy = 0`, `power = 1.0`,
`kit` (technique ids), `can_flee = false`, and `ai`:
`{weights = {}, read = 0.3, react = [1, 2], pace = 0.5, bluff = 0.0}`.

### `[settings.heatcraft]` (heatcraft)

| Field | Default | |
|---|---|---|
| `station` | `"workbench"` | location tag needed to craft |
| `fail_item` | none | what a failed batch makes |
| `fail_steps` | `3` | turns an unknown mixture burns |
| `unknown_band` | `[40, 60]` | band shown for an unknown mixture |
| `start_heat` | `50` | |
| `raise_by`, `lower_by` | `14`, `14` | heat change per move |
| `drift` | `[-10, 12]` | random drift per turn |
| `output` | `"bag"` | container the result goes to (and refunds) |
| `label` | `"Craft"` | button label |
| `idle_seconds` | `900` | a batch left alone this long is abandoned |

### `[settings.shop]` (shop)

| Field | Default | |
|---|---|---|
| `tag` | `"shop"` | location tag naming the shop there |
| `container` | `"bag"` | where bought items go and currency comes from |

### `[shops.<id>]` (shop)

| Field | Default | |
|---|---|---|
| `name` | required | display name |
| `currency` | required | an item id |
| `sells` | `{}` | item -> `{price, stock?}` (no stock = unlimited) |
| `buys` | `{}` | item -> price paid |
| `restock_seconds` | `0.0` | stock returns to full this often (0 = never) |

### `[recipes.<id>]` (heatcraft)

`ingredients` (item -> qty, matched exactly), `output` (item), `steps`,
`band = [lo, hi]` (0-100), `yields` (`steps + 1` quantities, by good turns),
`station = ""` (if set, the station tag's value must equal it).

## Text keys

| Key | Default |
|---|---|
| `action.unknown` | You can't do that. |
| `action.not_here` | You can't {action} here. |
| `action.cost` | You don't have enough {resource}. |
| `action.cooldown` | Not yet: {seconds}s. |
| `action.too_fast` | Slow down. |
| `action.bad_args` | That doesn't make sense. |
| `items.not_enough` | You don't have enough {item}. |
| `name.invalid` | Names are {min}-{max} letters, numbers, spaces, - _ or '. |
| `name.taken` | That name is taken. |
| `command.unknown` | Unknown command: {verb}. |
| `command.no_match` | You can't {verb} {what}. |
| `go.no_exit` | You can't get there from here. |
| `chat.empty`, `chat.nobody` | Say what? / No one called {name} is here to hear you. |
| `social.arrives`, `social.leaves`, `social.fades` | {name} arrives. / leaves. / fades from view. |
| `explore.found`, `explore.nothing` | You find {qty} {item}. / You find nothing. |
| `loot.found`, `loot.none` | Loot: {loot}. / No loot. |
| `haul.banked`, `haul.lost` | You stow your haul: {items}. / Your haul is lost: {items}. |
| `instance.busy`, `instance.locked` | Someone there is busy with something else. / Not now: finish what you are doing first. |
| `flow.won`, `flow.lost`, `flow.fled`, `flow.escaped` | You defeat the {foe}. / The {foe} defeats you. / You escape from the {foe}. / The {foe} gets away. |
| `flow.unknown`, `flow.not_fighting`, `flow.not_ready`, `flow.no_foe` | You don't know that technique. / You are not fighting. / Not ready. / Nothing to fight. |
| `flow.auto_on`, `flow.auto_off` | Auto / Manual (button labels) |
| `flow.encounter` | A {foe} blocks your path! |
| `heatcraft.begin`, `heatcraft.made`, `heatcraft.ruined`, `heatcraft.abandoned` | You begin a batch. / The batch yields {qty} {item}. / The batch is ruined. / You abandon the batch. |
| `heatcraft.empty`, `heatcraft.bad_move` | Add some ingredients first. / Raise, hold or lower the heat. |
| `heatcraft.raise`, `heatcraft.hold`, `heatcraft.lower` | Raise / Hold / Lower (button labels) |
