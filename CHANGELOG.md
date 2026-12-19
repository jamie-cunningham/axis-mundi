# Changelog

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
