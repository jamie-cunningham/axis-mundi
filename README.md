# axis-mundi

A genre-neutral engine for **scene-based multiplayer RPGs**: illustrated
portrait scenes instead of a 3D world, a shared map of scene nodes, real-time
one-press combat, crafting, items, room chat and presence. Games build on a
published release and add their own progression and rules.

- `server/` — Python 3.12+ package `axis_mundi` (FastAPI + SQLite)
- `client/` — Svelte 5 package `axis-mundi` (published from the root `package.json`)

Rules for agents and contributors: [CLAUDE.md](CLAUDE.md). History: [CHANGELOG.md](CHANGELOG.md).

**Docs: <https://jamie-cunningham.github.io/axis-mundi/>**: concepts, a
quickstart, and the full API, protocol and data-file reference.

## Install

```sh
pip install axis-mundi        # server (Python 3.12+)
npm install axis-mundi        # client (Svelte 5)
```

Games pin exact versions (`axis-mundi==0.1.0`, `"axis-mundi": "0.1.0"`) and
upgrade deliberately. Start with the
[quickstart](https://jamie-cunningham.github.io/axis-mundi/quickstart/), which
is also in [`examples/quickstart`](examples/quickstart).

## Development

```sh
cd server && uv run pytest -q && uv run ruff check .
npm install && npm test && npm run check
uv run --project server --group docs mkdocs serve   # docs at localhost:8000
```
