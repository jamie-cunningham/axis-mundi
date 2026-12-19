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

### `[items.<id>]`

| Field | Default | |
|---|---|---|
| `name` | required | display name |
| `desc` | `""` | description |
| `tags` | `{}` | the game's own properties |

A game may redeclare `items` with a subclass of `ItemDef` to add typed fields.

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
