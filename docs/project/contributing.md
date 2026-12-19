# Contributing

```sh
# server
cd server
uv run pytest -q
uv run ruff check . && uv run ruff format --check .

# client (from the repository root)
npm install
npm test && npm run check

# docs
uv run --project server --group docs mkdocs serve   # from the repository root
```

- Keep the engine genre-neutral: see [Architecture](../concepts/architecture.md#the-genre-neutral-rule).
- Tests use the neutral fixture world in `server/tests/data/`. Keep it
  neutral; never copy a game's data in.
- New data fields get a row in [Data files](../reference/data-files.md); new
  messages get a row in the [protocol](../reference/protocol.md); public Python
  get docstrings (they become the API reference).
- `examples/quickstart` is played by the test suite and quoted by the
  [Quickstart](../quickstart.md). Keep both in step.
