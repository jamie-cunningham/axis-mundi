# axis-mundi

A genre-neutral engine for **scene-based multiplayer RPGs**: illustrated
portrait scenes instead of a 3D world, a shared map of scene nodes, real-time
one-press combat, crafting, items, room chat and presence. Games build on a
tagged release and add their own progression and rules.

- `server/` — Python 3.12+ package `axis_mundi` (FastAPI + SQLite)
- `client/` — Svelte 5 package `axis-mundi` (published from the root `package.json`)

Rules for agents and contributors: [CLAUDE.md](CLAUDE.md). History: [CHANGELOG.md](CHANGELOG.md).

## Using it in a game

```toml
# server/pyproject.toml
dependencies = ["axis-mundi"]

[tool.uv.sources]
axis-mundi = { git = "https://github.com/jamie-cunningham/axis-mundi", rev = "5ca60d3f44f9ee926f5ba8de18cc5706259925b9", subdirectory = "server" }  # v0.1.0
```

```jsonc
// client/package.json
"dependencies": { "axis-mundi": "github:jamie-cunningham/axis-mundi#5ca60d3f44f9ee926f5ba8de18cc5706259925b9" }
```

### Server: the smallest game

```python
from dataclasses import dataclass
from axis_mundi.app import create_app
from axis_mundi.character import Character
from axis_mundi.content import load_content
from axis_mundi.game import Game, Stats
from axis_mundi.store import Store

@dataclass
class Hero(Character):
    level: int = 1

class MyGame(Game):
    character_cls = Hero

    def stats(self, p: Hero) -> Stats:          # the progression provider
        return Stats(hp=60 + 10 * p.level, energy=40, power=1.0, title=f"Level {p.level}")

def make_game():
    return MyGame(load_content("data"), Store("game.db", Hero))

app = create_app(make_game, title="My Game", static_dir="client/build")
```

Extension points (override on your `Game` subclass): `stats` (required),
`new_character`, `tick`, `on_active`, `on_death`, `death_text`, `on_offline`,
`extra_state`, `extra_presence`, `extra_content`, `apply_item`. Add routes with
`create_app(extend=lambda router, deps: ...)`; `deps.game` and `deps.player`
are FastAPI dependencies. Add data with a `Content` subclass and
`load_content(dir, cls=MyContent, extra={...}, validators=[...])`.

### Client

```ts
import type { CoreState, CombatView } from 'axis-mundi/protocol';
import { sceneLibrary } from 'axis-mundi/scene';
import SceneArt from 'axis-mundi/SceneArt.svelte';
import Sheet from 'axis-mundi/Sheet.svelte';
```

`<SceneArt {scene} {id}>` draws sky, ridges and ground; pass your prop art as a
`props` snippet (and gradients as a `defs` snippet).

## Data files (in the game's data folder)

| File | Holds |
|---|---|
| `combat.toml` | `[combat]` mode, start range/energy, `energy_name`, `starting_kit`; `[gcd]`, `[beat]`; `[statuses.*]`; `[actions.*]` (the technique catalog); `[auto_fill.gcd]` / `[auto_fill.beat]` AI profiles |
| `items.toml` | `[item_id]` name, desc, `use = { heal, energy }` |
| `world.toml` | `[world] start`, `features`; `[death] respawn, respawn_hp_fraction, lose_haul`; `[zones.*]` (unknown keys go to `Zone.extra`); `[enemies.*]` |
| `crafting.toml` | `[crafting] station, station_name, fail_item, fail_steps, start_heat, raise, lower, drift`; `[recipes.*]` |

Action fields: `kind` (strike, technique, guard, feint, evade, move, recover),
`category` (offense, defense, movement, utility), `cost`, `gain`, `damage`,
`reach`, `move`, `interrupts`, `defense.<kind>`, `on_defend.<kind>`,
`baits.<kind>`, `airborne`, `flee_chance`; gcd: `cast`, `recovery`,
`cooldown`, `active`, `uninterruptible`, `fragile`, `disguise`; beat:
`posture`, `windup`, `tell`. See `server/tests/data/combat.toml` for a full kit.

## Protocol

REST under `/api` with `Authorization: Bearer <token>`: `register`, `state`,
`content`, `travel`, `explore`, `use`, `auto_fill`, `combat_mode`,
`craft/start`, `craft/tend`. WebSocket `/ws?token=`: client sends `chat`,
`whisper`, `use` (one press), `ping`; server sends `state`, `presence`,
`chat`, `chat_history`, `combat_start`, `combat_tick` (gcd), `beat_start`,
`beat_result`, `posture` (beat), `combat_end`. Types: `client/src/protocol.ts`.

## Development

```sh
cd server && uv run pytest -q && uv run ruff check .
npm install && npm test && npm run check
```
