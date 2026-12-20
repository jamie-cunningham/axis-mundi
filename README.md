# axis-mundial

The machinery for **persistent, scene-based, multiplayer RPGs**: a shared
map of scenes, entities with game-defined data, one action pipeline, events,
time, persistence, chat, and a protocol any client can render. Core knows the
genre's nouns and verbs and none of a game's rules: games are lists of
systems, and reusable rule systems ship as optional kits.

- `server/` — Python 3.12+ package `axis_mundial` (FastAPI + SQLite)
- `client/` — Svelte 5 package `axis-mundial` (published from the root `package.json`)

Rules for agents and contributors: [CLAUDE.md](CLAUDE.md). History: [CHANGELOG.md](CHANGELOG.md).

**Docs: <https://jamie-cunningham.github.io/axis-mundial/>**: concepts, a
quickstart, and the full API, protocol and data-file reference.

## Install

```sh
pip install axis-mundial        # server (Python 3.12+)
npm install axis-mundial        # client (Svelte 5)
```

Games pin exact versions (`axis-mundial==0.3.0`, `"axis-mundial": "0.3.0"`) and
upgrade deliberately. Start with the
[quickstart](https://jamie-cunningham.github.io/axis-mundial/quickstart/), which
is also in [`examples/quickstart`](examples/quickstart).

## Development

```sh
cd server && uv run pytest -q && uv run ruff check .
npm install && npm test && npm run check
uv run --project server --group docs mkdocs serve   # docs at localhost:8000
```
