# axis-mundial: rules for agents

This repo is a **genre-neutral engine** for scene-based multiplayer RPGs: a
Python server package (`server/axis_mundial`) and a Svelte 5 client package
(`client/src`, published from the repo root `package.json`). Games depend on a
**published release** and add their own rules on top.

## Ownership

- Only the **xianxia-game** Claude project (github.com/jamie-cunningham/xianxia-game)
  changes this repo. Every other project reads it and never pushes here.
- Other projects ask for changes by **opening a GitHub issue** on this repo:
  what they need, why, and the smallest API that would do. The owner project
  builds it, gets it released, and replies on the issue with the version.
- Never edit an installed copy of the engine inside a game repo.

## What belongs here

Genre-neutral systems only. A system belongs in the engine when **two games
need it** or it has **no genre vocabulary**:

- combat rules (gcd "Flow" and beat modes), statuses, AI controllers, ranges
- scenes / zones, travel, exploring, encounters, loot, items, haul banking
- heat-band crafting minigame, starting kit, technique mastery by use
- room chat, whispers, presence, journal lines
- persistence (`Store`), the FastAPI app factory, the WebSocket protocol
- client: wire types, scene renderer, feed timing, idle watcher, generic UI

## What never belongs here

Anything with genre vocabulary or a single game's rules. In particular:
**qi, cultivation, realms, minor stages, meditation, Breath Cycle, heart
demons, breakthroughs, pills, classes, levels, mana, death regression**.
These live in the game, through the extension points:

| Extension point | Where |
|---|---|
| progression provider (`stats(p)`: max hp, max energy, power, title) | `Game.stats` |
| extra persistent fields | subclass `Character`, set `Game.character_cls` |
| idle catch-up / regen / offline progress | `Game.tick` |
| active play began, death rules, last connection closed | `on_active`, `on_death`, `on_offline` |
| extra state / presence / content fields | `extra_state`, `extra_presence`, `extra_content` |
| extra data files and checks | subclass `Content`, `load_content(cls=, extra=, validators=)` |
| per-zone game keys | unknown zone keys land in `Zone.extra` |
| extra routes | `create_app(extend=fn(router, deps))` |
| item effects beyond heal / energy | override `Game.apply_item` (call super) |

The combat pool is called **energy** in code and on the wire. A game names it
for display with `[combat] energy_name` (e.g. "Qi", "Mana", "Stamina").
No action id, item id, zone id or flavour text is hard-coded in engine code:
all of it is data. AI reasons about action *kinds*, never posture text.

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
