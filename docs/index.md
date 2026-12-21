# axis-mundial

**The machinery for persistent, scene-based, multiplayer RPGs.**

axis-mundial runs games that look like an illustrated graphical MUD: the world
is a map of scenes, players move between them, act on what is there, and talk
to whoever is standing in the same place. The world keeps going while they are
away.

The engine knows the genre's nouns and verbs (entities, locations, items in
containers, resources, actions, effects, events, time) and does the boring
parts: validation, persistence, the action pipeline, the network protocol and
the generic client. It never knows a game's rules. Combat, progression,
crafting and everything else with a name are **systems** a game writes, or
optional **kits** it borrows.

<div class="grid cards" markdown>

- **[Quickstart](quickstart.md)**: a complete tiny game in one Python file and one data file.
- **[Concepts](concepts/index.md)**: the three tiers, the pipeline, and how a game plugs in.
- **[Data files](reference/data-files.md)**: how content is laid out and checked.
- **[Protocol](reference/protocol.md)**: the HTTP and WebSocket API a client talks to.

</div>

## What is in the box

| Server (`pip install axis-mundial`) | Client (`npm install axis-mundial`) |
|---|---|
| `World`: systems, content, entities, locations, the action pipeline | Wire types for the view, affordances and messages |
| Components, definitions and settings as Pydantic models, validated at boot | Client runtime (connection, store, feed, commands), layer scene renderer, default kit views |
| Resources with clamping and offline regen; containers and item transfers | `<Sheet>` bottom panel, feed timing, idle watcher |
| Events, scheduled jobs, world ticks, catch-up for idle time | Placeholder avatar helpers |
| Room chat, whispers, presence; groups with roles and group chat; two-player trades | Groups and trade panels |
| NPCs moved by controllers on the world clock; ledgers for conserved quantities | |
| Runtime locations from templates; when / if / then triggers in data | |
| SQLite storage behind a `Store` interface; FastAPI app factory | |
| TypeScript generation from a game's models; a test harness | |
| Kits: explore tables, loot tables, haul banking, Flow combat, heat-band crafting, shops | |

## What is *not* in the box

Any game rule: damage, classes, levels, mana, cultivation, meditation,
recipes, death penalties. A game writes those as systems. If two games want
the same rule system, it becomes a kit.

## Games built on it

- [xianxia-game](https://github.com/jamie-cunningham/xianxia-game): a
  cultivation game with idle meditation, realms and breakthroughs. The engine
  was extracted from it, and its project may change the engine.
