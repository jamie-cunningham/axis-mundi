# Architecture

axis-mundial is two packages released together from one repository:

- **Server**: the Python package `axis_mundial` (PyPI: `axis-mundial`). It's
  authoritative for everything: the client only sends intentions (travel
  here, press this technique) and draws what the server says.
- **Client**: the npm package `axis-mundial`, written in TypeScript and Svelte 5.
  It has wire types and UI building blocks, not a finished client. Every game
  draws its own.

```mermaid
flowchart LR
    subgraph Game["Your game"]
      G[Game subclass<br/>stats, hooks, routes]
      D[(data/*.toml)]
      C[Client UI]
    end
    subgraph Engine["axis-mundial"]
      A[app: FastAPI factory<br/>REST + WebSocket]
      E[game: Game base<br/>loop, combat, crafting, items]
      H[hub: chat + presence]
      K[combat: rules, sessions, AI]
      S[store: SQLite JSON]
      L[content: loader + validation]
    end
    C -- REST / WS --> A
    A --> E
    G -. subclasses .-> E
    D --> L --> E
    E --> H
    E --> K
    E --> S
```

## Server layers

| Module | Job | Pure? |
|---|---|---|
| `content` | Load and validate TOML into frozen dataclasses | yes |
| `combat.engine`, `combat.realtime` | Combat rules: one beat, one tick | yes |
| `crafting` | Crafting minigame rules | yes |
| `character` | The saved record and item bookkeeping | yes |
| `combat.session`, `combat.rt_session`, `combat.ai` | Clocks around the rules, and NPC brains | asyncio |
| `hub` | Who is connected where; chat and presence fan-out | asyncio |
| `store` | Persistence | I/O |
| `game` | The loop: validate a request, mutate, save, return state | orchestrates |
| `app` | HTTP and WebSocket transport | I/O |

The rule modules take no clock and do no I/O, and randomness comes from an
`rng` you pass in, so tests can drive them exactly. `Game` takes a `clock` and
an `rng` for the same reason.

## Idle catch-up instead of a world tick

There is no global loop advancing every character. Whenever the engine touches
a character (a request, a state read, a fight ending), it first calls
`Game.tick(p, now)`, which credits whatever should have happened since
`p.last_tick`: regeneration, offline progress. A character who logged off for
a week catches up in one call. That's what makes idle progression cheap.

## The genre-neutral rule

The engine never names a genre concept. Its combat pool is **energy**, not
mana or qi. No action, item or zone id appears in engine code: all of it is
data. NPC AI reasons about action *kinds* (strike, guard, technique...), never
about flavour text. Anything with genre vocabulary goes in the game, through
the [extension points](games.md). The engine's
[CLAUDE.md](https://github.com/jamie-cunningham/axis-mundial/blob/main/CLAUDE.md)
spells the rule out for agents working on it.
