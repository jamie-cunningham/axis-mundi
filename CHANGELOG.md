# Changelog

## 0.2.0

**Breaking: a new core.** The engine is now machinery only: the genre's nouns
and verbs plus orchestration. Every rule system moved out to kits or games.
See the [core redesign proposal](https://claude.ai/artifact/Srb5XbjY4uNXd1M5EWu1zi)
for the reasoning and the 0.2-0.5 plan.

- **New:** `World` with one action pipeline (authorize, catch up, check,
  resolve, apply effects, emit events, persist, push views), atomic per action.
- **New:** systems instead of a `Game` subclass: `System` with `@action`,
  `@guard`, `@on`, `@catch_up`, `@every`; `Requires` (location tags, costs,
  items, cooldowns); affordances.
- **New:** Pydantic `Component`, `Definition`, `Settings` and `Ref`; content
  is any `.toml` files with `[<kind>.<id>]`, `[settings.<system>]` and
  `[text]` tables, all validated at boot.
- **New:** entities (players and NPCs), resources with clamping and offline
  regen, containers with give/take/transfer, location state, scheduled events
  that survive restarts, world ticks.
- **New:** player-facing text is data: every message has a key and an English
  default, overridable in `[text]`.
- **New:** protocol 2: one `view` (you, scene, affordances, systems) pushed on
  change; `POST /api/act` and WebSocket `act` / `text` replace per-feature
  routes; typed commands are resolved on the server.
- **New:** `axis_mundial.typegen` generates TypeScript from a game's models;
  `axis_mundial.testing` has `FakeClock`, `make_world` and `Player`.
- **New:** kits `explore` (explore tables), `loot` (loot tables, `Loot`
  effect) and `haul` (banking in safe places, loss on an event).
- **Removed:** `Game`, `Character`, `Stats`, the old `Content` dataclasses and
  data files (`combat.toml`, `items.toml`, `world.toml`, `crafting.toml`
  formats), Beat combat, Flow combat and heat-band crafting (both return as
  kits on instances in 0.3.0), `Hub`, the per-feature REST routes, and the
  client's combat, crafting and state types.

### Migration from 0.1.0

0.2.0 has no combat or crafting, so xianxia-game stays on 0.1.0 until 0.3.0,
which ports it and ships a save migration. New games should start on 0.2.0.

| 0.1.0 | 0.2.0 |
|---|---|
| `class MyGame(Game)` with hooks | a list of `System`s passed to `World` |
| `Character` subclass fields | `Component`s |
| `Stats` / progression provider | `ResourceSpec(max=fn)`; titles and levels in your components and views |
| `Game.tick` | `@catch_up` handlers and `ResourceSpec(regen=)` |
| `on_active`, `on_death`, `on_offline` | `@on("action.started")`, your own death event, `@on("entity.disconnected")` |
| `extra_state` / `extra_presence` / `extra_content` | `System.view` / `presence` / `content_view` |
| `Content` subclass + `load_content(extra=, validators=)` | `System.definitions`, `settings`, `validate` |
| `Zone.extra` | `tags` on `[locations.<id>]` |
| `zones.*.risk = "safe"` | `tags = { safe = true }` (haul kit) |
| `zones.*.explore` lists | `[explore_tables.*]` + `tags = { explore = "<id>" }` |
| enemy `loot` | `[loot_tables.*]` + the `Loot` effect |
| `create_app(make_game, extend=fn(router, deps))` | `create_app(world, extend=fn(router, world))` |
| `/api/travel`, `/api/explore`, `/api/use`... | `POST /api/act {"action", "target", "args"}` |
| `CoreState` (client) | `View<S>` |

## 0.1.0

First release, extracted from xianxia-game.

- Server (`axis_mundial`): data loading (`combat.toml`, `items.toml`,
  `world.toml`, `crafting.toml`), both combat modes (gcd "Flow" and beat) with
  AI and auto-fill, zones/travel/explore/loot, haul banking, items, heat-band
  crafting, room chat/whispers/presence hub, SQLite JSON store, FastAPI app
  factory with an `extend` hook, and the `Game` / `Character` extension points.
- Client (`axis-mundial` npm package): wire protocol types, `sceneLibrary` and
  `ridgePath`, `<SceneArt>` (game supplies props via a snippet), `<Sheet>`,
  feed timing, `IdleWatcher`, avatar helpers.
- Packaging: MIT licensed; published to PyPI and npm as `axis-mundial` from
  GitHub releases (trusted publishing). Docs site with concepts, quickstart
  (`examples/quickstart`, played by the tests) and API reference.
- Naming: the combat pool is `energy` (`cost`, `gain`, `energy_regen`,
  `start_energy_fraction`, `pass_gain`); crafting moves are
  `raise` / `hold` / `lower`.
