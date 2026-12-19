# axis-mundial

**A genre-neutral engine for scene-based multiplayer RPGs.**

axis-mundial runs games that look like an illustrated graphical MUD: the world
is a map of hand-drawn portrait *scenes* rather than a 3D space, players move
between them, explore, fight in real time with one-press techniques, craft,
trade items and talk to whoever is standing in the same scene. Progress keeps
accruing while players are offline.

The engine owns everything those games share. Each game adds its own
progression, rules and art on top through a handful of extension points.

<div class="grid cards" markdown>

- **[Quickstart](quickstart.md)**: a complete tiny game in one file and four data files.
- **[Concepts](concepts/index.md)**: how the pieces fit, and where your game plugs in.
- **[Data files](reference/data-files.md)**: every field the engine reads from TOML.
- **[Protocol](reference/protocol.md)**: the HTTP and WebSocket API your client talks to.

</div>

## What is in the box

| Server (`pip install axis-mundial`) | Client (`npm install axis-mundial`) |
|---|---|
| Real-time combat: Flow (tick-queued global cooldown) and Beat modes, statuses, ranges, NPC AI, auto-fill | Wire protocol types for every message |
| Scenes, travel, exploring, encounters, loot, haul banking, death and respawn | Scene library and the `<SceneArt>` portrait renderer |
| Items and a heat-band crafting minigame | `<Sheet>` bottom panel, floating feed timing, idle watcher |
| Room chat, whispers, presence | Placeholder avatar helpers |
| SQLite persistence, FastAPI app factory, WebSocket hub | |

## What is *not* in the box

Anything with genre vocabulary: classes, levels, mana, cultivation realms,
meditation, specific death penalties. Those are your game's job. The engine
calls its combat resource **energy**, and your game names it ("Mana",
"Stamina", "Qi") in one line of data.

## Games built on it

- [xianxia-game](https://github.com/jamie-cunningham/xianxia-game): a
  cultivation game with idle meditation, realms and breakthroughs. It is the
  game the engine was extracted from, and this project owns the engine.
