# Reference

- [Data files](data-files.md): every field of `combat.toml`, `items.toml`, `world.toml` and `crafting.toml`.
- [HTTP and WebSocket protocol](protocol.md): every route and message.
- [Client package API](client.md): the npm package's exports.
- Python API: generated from the source docstrings, one page per module. Start with [`axis_mundial.game`](python/game.md).

The public surface covered by semver is the modules listed in
`axis_mundial/__init__.py`, the client package's exports, the protocol, and the
data file formats.
