# axis-mundial: rules for agents

This repo is a **genre-neutral engine** for scene-based multiplayer RPGs: a
Python server package (`server/axis_mundial`) and a Svelte 5 client package
(`client/src`, published from the repo root `package.json`). Games depend on a
**published release** and add their own rules on top.

## Ownership

- The **Multiplayer RPG Engine** Claude project develops and maintains this
  repo. The **xianxia-game** project (github.com/jamie-cunningham/xianxia-game)
  may change it too. Every other project reads it and never pushes here.
- Other projects ask for changes by **opening a GitHub issue** on this repo:
  what they need, why, and the smallest API that would do. An owner project
  builds it, gets it released, and replies on the issue with the version.
- Never edit an installed copy of the engine inside a game repo.

## What belongs here: three tiers

The design is in the [core redesign proposal](https://claude.ai/artifact/Srb5XbjY4uNXd1M5EWu1zi)
(approved by Jamie 2026-12-19; releases 0.2-0.5 follow its plan).

- **Core** (`server/axis_mundial/*.py`): machinery with no game rule in it.
  The genre's nouns (Entity, Component, Resource, Location, Container,
  Definition, Clock, Instance, Controller; Group from 0.5) and verbs
  (the action pipeline, Effect, Event, catch-up/tick, persistence, the view and
  affordances), plus transport, typegen and the test harness. From 0.5 also
  groups, trades, NPC controllers, ledgers, runtime locations and triggers.
- **Kits** (`server/axis_mundial/kits/`): optional reusable rule systems
  (explore, loot, haul, Flow combat, heat-band crafting, shop). They import
  only public core modules, never each other; core never imports kits. Tests in
  `test_boundaries.py` enforce this.
- **Games**: everything else, as systems in the game's repo.

A rule (how damage works, how characters grow, what death costs) never goes
in core. A core feature must be used by both target games or be pure
machinery. A kit only one game uses moves into that game.

## What never belongs here

Any genre vocabulary or single game's rule, in core or kits: **qi,
cultivation, realms, minor stages, meditation, Breath Cycle, heart demons,
breakthroughs, pills, classes, levels, mana, death regression**. No action id,
item id, location id or player-facing sentence is hard-coded in engine code:
ids are data, and every sentence is a text key with a default that `[text]`
overrides. Location `tags` have no meaning to core.

## How games extend the engine

| Need | Mechanism |
|---|---|
| persistent data on entities / locations | `Component` subclasses in `System.components` |
| content files | `Definition` subclasses in `System.definitions`, `Ref` for links |
| tuning | a `Settings` model in `System.settings` (`[settings.<name>]`) |
| pools (hp, qi, mana...) | `System.resources()` -> `ResourceSpec` |
| something to do | `@action` (+ `Requires`, `@spec.check`, `@spec.affordances`) |
| veto other actions | `@guard` |
| react to anything | `@on(event)`; emit your own with `ctx.emit` |
| idle / offline progress | `@catch_up`, `ResourceSpec(regen=)` |
| world clock | `@every(seconds)`, `ctx.schedule` |
| what the client shows | `System.view`, `presence`, `content_view`, `view_model` |
| custom state changes | subclass `Effect` |
| a fight, batch or other bounded activity | an `Instance` type in `System.instances`, opened with `ctx.open_instance` |
| NPC or auto-play decisions | a `Controller`: `decide` on an instance seat, `think` for an NPC with a `Mind` (`System.controllers`) |
| parties, guilds, sects | `[group_types.*]` data + group effects; role powers checked in your actions |
| player exchange, shops | core `trade`; the `shop` kit |
| conserved quantities | `[ledgers.*]` + `ctx.draw` / `release` / `shift` |
| dungeon runs, rooms made on demand | template locations + `ctx.open_location` |
| simple quest steps and reactions | `[triggers.*]` data, `Marks` flags and counters |
| your own world-level state | `uow.state(key)` in an effect, `ctx.state(key)` to read |
| extra routes | `create_app(extend=fn(router, world))` |

## Versioning and releases

- Semver on the public surface listed in `server/axis_mundial/__init__.py`
  and `client/src/index.ts`, plus the HTTP/WebSocket protocol and the data
  file formats. While on 0.x, a **minor** bump may break; say so in
  `CHANGELOG.md` with a migration note.
- Keep `server/pyproject.toml`, `server/axis_mundial/__init__.py` and the root
  `package.json` versions equal (CI checks).
- Releases publish to **PyPI and npm** (`axis-mundial` on both) from
  `.github/workflows/publish.yml` when Jamie publishes a GitHub release
  tagged `vX.Y.Z`. PyPI goes live at once; npm gets a staged version that
  Jamie approves with 2FA (`npm stage approve`). Agent sessions can't create
  tags or releases: prepare the version bump and changelog in a PR, then ask
  Jamie to release and approve the npm stage.
- Games pin exact registry versions (`axis-mundial==X.Y.Z`, `"axis-mundial": "X.Y.Z"`).

## Docs

- The site (`docs/`, `mkdocs.yml`) deploys to GitHub Pages from `main`.
  Build locally with `uv run --project server --group docs mkdocs serve`.
- A change to behaviour, data fields, the protocol or the public API updates
  the matching docs page in the same PR. Public Python needs docstrings
  (they are the API reference). `examples/quickstart` is quoted by the docs
  and played by `tests/test_quickstart.py`.

## Working here

- Server: `cd server && uv run pytest -q && uv run ruff check . && uv run ruff format --check .`
- Docs: `uv run --project server --group docs mkdocs build --strict` (from the root)
- Client: `npm install && npm test && npm run check` (from the repo root)
- Tests use the genre-neutral fixture world in `server/tests/data/`. Keep it
  neutral; never copy a game's data in verbatim.
- All tuning lives in data files. Explain new data fields in `README.md`.
