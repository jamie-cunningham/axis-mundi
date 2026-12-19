# World and the loop

## Scenes

The world is a graph of **zones**, one portrait scene each. A zone has a name,
a description, `exits` (other zone ids), a `risk`, and optionally an `explore`
table and `features`.

- **safe** zones: nothing can hurt you. Arriving banks your haul.
- **wild** zones: exploring can start fights. Dying here loses the haul.

New characters start in `[world] start` and respawn in `[death] respawn`.

## The core loop

```mermaid
flowchart LR
    T[travel] --> X[explore]
    X -->|gather| H[(haul)]
    X -->|encounter| F[fight]
    F -->|victory: loot| H
    F -->|defeat| R[respawn,<br/>haul lost]
    H -->|reach a safe zone| I[(inventory)]
    I --> C[craft at a station]
    I --> U[use items]
```

Every step is a `Game` method behind a route. Each one ticks the character
(idle catch-up), validates the request, mutates state, saves, and returns the
full state:

| Method | Route | Notes |
|---|---|---|
| `travel(p, dest)` | `POST /api/travel` | must be an exit. Banks the haul in safe zones. |
| `explore(p)` | `POST /api/explore` | rolls the zone's weighted `explore` table: `gather`, `encounter` or `nothing` |
| `use_item(p, id)` | `POST /api/use` | engine effects `heal` and `energy`, more via `apply_item` |
| `craft_start` / `craft_tend` | `POST /api/craft/*` | see [Crafting](crafting.md) |

All of them refuse with a `GameError` while the character is in a fight.

## Haul and inventory

Items a character picks up in the wild go to `haul`. They're usable (spending
haul first), but they aren't safe until the character reaches a safe zone,
where they move to `inventory`. That's the push-your-luck tension of every
trip out.

## Death

When a fight is lost, the engine:

1. empties the haul into `summary["lost"]` (if `[death] lose_haul`, the default),
2. moves the character to `[death] respawn`,
3. calls `on_active(p)`,
4. sets hp to `respawn_hp_fraction` of max (default 30%),
5. calls your `on_death(p, summary)`,
6. writes `death_text(p, summary)` to the journal.

The summary is sent to the client in `combat_end`, so put anything your death
screen needs into it.

## Idle progress

Between requests nothing runs. The next time the engine touches a character it
calls `tick(p, now)`, and your game credits the elapsed time. A pure
function of `(state, last_tick, now)` keeps offline and online progress
identical. xianxia-game's meditation (qi refill, then progress toward a
breakthrough gate) is built entirely on this hook.
