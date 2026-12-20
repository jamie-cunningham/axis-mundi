# Architecture

## Three tiers

What each tier is allowed to know is the whole design.

| Tier | Knows | Never knows | Ships as |
|---|---|---|---|
| **Core** | Entities, components, resources, locations, containers, definitions, actions, effects, events, time, persistence, transport, the view | Any game rule or number: damage, stats, recipes, death penalties, what "safe" means | `axis_mundial` |
| **Kits** | One reusable rule system, through the public core API only | Any one game's content or vocabulary | `axis_mundial.kits.*` |
| **Game** | Its systems, content, vocabulary, art and UI | Engine internals | The game's repository |

Core never imports a kit, and kits import only public core modules (the test
suite checks both). A kit that only one game ends up using moves into that
game.

## The genre-neutral rule

A feature belongs in **core** if it is machinery with no rule in it (a
scheduler, a ledger, a container transfer), or if every game in the genre
needs it in the same shape (moving between locations, room chat). A **rule**
(how damage works, how a character grows, what happens on death) belongs in a
game. If two games want the same rule system, it can become a **kit**.

## Layers

```mermaid
flowchart TB
  data["Data files (TOML)"] --> content["Content: definitions, settings, texts (validated)"]
  content --> world
  subgraph world["World"]
    pipeline["Action pipeline"] --> effects["Effects"] --> events["Events"] --> handlers["System handlers"]
    handlers --> effects
  end
  systems["Systems: the game's own + kits"] --> world
  world --> store["Store (SQLite)"]
  world --> app["App: REST + WebSocket"]
  app --> client["Client: view, affordances, messages"]
```

- **Content** (`content.py`): every `.toml` file in the data folder, loaded into
  the systems' Pydantic models and checked at boot.
- **World** (`world.py`): owns the entities, locations and the pipeline.
- **Instances** (`instance.py`): bounded activities (fights, batches) with
  their own state, clock and controllers; see [Instances](instances.md).
- **Systems** (`system.py`): the game's rules and the kits, declared with
  decorators.
- **Store** (`store.py`): plain records behind an interface; SQLite today.
- **App** (`app.py`): a few REST routes and one WebSocket; pushes fresh views
  after every change.

## The action pipeline

Every change to the world, from a button press, a typed command, a scheduled
job or an NPC, goes through one path:

1. **Authorize**: rate limit; the actor exists.
2. **Catch up**: resource regen and `@catch_up` handlers for the time since the
   actor was last brought up to date.
3. **Check**: `Requires` (location tags, resource costs, items, cooldown), then
   every `@guard`, then the action's own `@check`s. A refusal carries a
   player-facing message.
4. **Started**: the `action.started` event. Its handlers' effects apply first
   (e.g. "any action ends meditation").
5. **Resolve**: costs are paid, then the resolver returns effects.
6. **Apply**: effects apply in order; each may emit events, whose handlers
   return more effects.
7. **Persist**: the whole unit of work commits in one store transaction.
8. **Present**: viewers whose view changed get it pushed.

If anything refuses or an effect fails, nothing changes. The pipeline is
synchronous (no `await` inside), so actions never interleave.

## Why this shape

- **Server-authoritative.** Clients send intentions; the server decides. That
  is the baseline against cheating and botting.
- **Effects, not mutation.** Resolvers are plain functions of the world and the
  RNG. They are easy to test, and atomicity comes free.
- **Systems, not a subclass.** A game composes systems instead of overriding a
  growing list of hooks, and kits are just systems someone else wrote.
- **Schemas everywhere.** Core can't know what is on an entity, so games
  declare it as Pydantic models. Core uses them to validate data, check action
  arguments, migrate saves and generate the client's types.
- **One version across PyPI and npm.** Server and client share a protocol.

## Scaling boundary

Locations and instances own their state and their event
streams. Nothing reaches across them except through the pipeline, so a busy
place could later run in its own process without changing games.
