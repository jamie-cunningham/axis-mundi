# Changelog

## 0.4.0

**Client runtime.** The npm package now runs a game's client: connection,
store, feed, commands and default views. The server and protocol are
unchanged (still protocol 2).

- **New:** `Client` (`axis-mundial/runtime`): REST + WebSocket with
  reconnect and resume, a reactive store of the view, the current instance and
  its events, the feed (chat once each, journal lines, errors), `act` / `send`
  / `press` / `run`, and listeners.
- **New:** `matchCommand` and `splitName` (`axis-mundial/commands`): typed
  text resolves to an affordance on the client; the rest goes to the server.
- **New components:** `SceneLayers`, `Hotspots`, `Affordances`, `Feed`,
  `Presence`, `CommandBar`, `InstanceHost`, and default kit views
  `kits/FlowFight` and `kits/Heatcraft`.
- **Breaking:** scenes are layers. `SceneDef` is `{layers, props, hotspots}`
  (`width`/`height` optional); `sky`, `sun`, `ridges`, `horizon` and `ground`
  are gone, along with `Ridge`, `ridgePath` and `<SceneArt>`. Hotspots name
  an `action` (+ `target`) and show only while that affordance exists;
  `command` still works for client-side commands.
- **Breaking:** peer dependency is now `svelte@^5.16` (class objects).

Migrating scenes from 0.3:

| 0.3 key | 0.4 layer |
|---|---|
| `sky: [a, b]` | `{type: "gradient", from: a, to: b, h: horizon + 2}` |
| `sun: {x, y, r, color}` | `{type: "disc", x: x*0.6, y: y*0.8, r: r*0.7, color, o: 0.85}` (0.3 drew it scaled) |
| `ridges` | a game layer type (register a component in `SceneLayers layers`) |
| `ground: [a, b]` + `horizon` | `{type: "gradient", from: a, to: b, y: horizon}` |
| hotspot `command: "go hall"` | `action: "go", target: "hall"` |

## 0.3.0

**Instances, Flow combat and heatcraft.** Additive for 0.2.0 games except
where noted; xianxia-game moves onto this release.

- **New:** instances (`axis_mundial.instance`): bounded activities with their
  own state and clock. `ctx.open_instance(type, sides, **params)` opens one;
  members' commands run in memory (`Instance.act`), fixed-clock types get
  `step()`; `close()` applies the result in one unit of work. Seats and
  `Controller`s make NPCs, auto-play and PvP one code path. Members are
  locked to the instance's commands plus chat; idle instances are abandoned;
  a restart abandons open instances and calls `recover()` to refund. Types
  with `catch_up = True` keep members' idle progress running. A world action
  or handler that sets an instance's `outcome` closes it on commit.
- **New:** events `instance.opened` and `instance.closed`; `World.tick_instances`
  (the app runs it every 50 ms); `World.instance_of`, `World.instance_view`;
  `System.instances`; `testing.run_for` and `Player.instance` / `updates`.
- **New:** protocol: the view gains `instance` (null outside one), and members
  get `{"type": "instance", ...}` messages. While in an instance, the view's
  `affordances` hold only the world actions it allows. `PROTOCOL` stays 2.
- **New kit:** Flow combat (`axis_mundial.kits.flow`), ported from 0.1.0's
  gcd mode onto instances: `[techniques.*]`, `[statuses.*]`, `[foes.*]`,
  `[settings.flow]`, the `Kit` component, `FlowBrain`, `flow.ended`, and a
  configurable defeat event. Range bands are data.
  The viewer's `systems.flow` view is `{kit, auto}`; `/api/content` lists
  each technique's timing, damage, reach and movement for clients.
- **New kit:** heatcraft (`axis_mundial.kits.heatcraft`): the heat-band
  crafting minigame as an event-driven instance, `[recipes.*]`,
  `[settings.heatcraft]`, `heatcraft.finished`.
- **New:** `axis_mundial.migrate.migrate_legacy` imports 0.1 character saves
  (same ids and tokens) with a `convert` hook for the game's own fields.
- **Changed:** the haul kit empties the haul before other `lose_on` handlers
  run (a death handler that moves the entity to a safe place no longer banks
  it first).
- **New (client):** `InstanceView`, `InstanceMessage` and `InstanceEvent`
  types; `axis-mundial/kits/flow` and `axis-mundial/kits/heatcraft`.

### Migration from 0.2.0

Nothing breaks for systems. A client that switches on `View` keys should
expect `instance`. From 0.1.0: use the Flow and heatcraft kits (renames below)
and import saves with `migrate_legacy`.

| 0.1.0 | 0.3.0 |
|---|---|
| `[actions.*]` in `combat.toml` | `[techniques.*]` |
| `[statuses.*] forced_pass`, `duration` | `stun`; `duration` (beats) is gone |
| `[gcd]` and `[combat]` | `[settings.flow]` (`tick_seconds`, `default_recovery`, `buffer_seconds`, `energy_regen`, `damage_scale`, `start_range`, `start_energy_fraction`, `starting_kit`) |
| `[auto_fill.gcd]` | `[settings.flow] auto_fill` |
| actions' `posture`, `windup` | removed (beat mode) |
| enemies in `world.toml` | `[foes.*]` (`hp` -> `health`; `loot` goes in your own handler of `flow.ended`) |
| `kind in ("guard", "evade")` opens a defense | any technique with `defense` and `active` |
| `[crafting]`, `[recipes.*]` | `[settings.heatcraft]` (`raise` -> `raise_by`, `lower` -> `lower_by` as a positive number, `station` is a location tag), `[recipes.*]` |
| `Character.kit` | the `Kit` component |
| `Character.mastery` | your own component; feed it from `flow.ended` `uses`, return `damage_mult` from `Flow.fighter` |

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
