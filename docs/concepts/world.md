# The world

## Entities

An `Entity` is anything that acts or is acted on: a player character, an NPC,
a unique item. It has an id, a `kind` (game-defined), a name, a location, and:

- **components**: typed data from the systems (`entity.get(Experience)`)
- **resources**: current values of its pools (`entity.resources["hp"]`)
- **containers**: item stacks by container name (`entity.containers["bag"]`)
- a **journal**: recent lines written by systems

Players have a login token; NPCs don't. Create players with
`world.create_character(name)` and NPCs with `world.spawn(kind, name, location, components)`.
NPCs are always loaded and always present; players are present while online.

## Components

```python
class Experience(Component):
    level: int = 1
    xp: int = 0
```

Each component class is stored under its `key` (the snake-cased class name).
When you change the fields of a component that is already in saves, bump
`version` and override `migrate(data, version)`. Components no current system
declares are kept untouched in the save, so removing a system loses nothing.

## Resources

```python
ResourceSpec("hp", "Health", max=lambda e: 50 + 10 * level(e), regen=None)
ResourceSpec("stamina", "Stamina", max=30, regen=0.5, kinds=("character",))
```

Core stores the current value, clamps every change to `0..max`, credits
`regen` (per second) on catch-up, fills new entities to `start × max`, and
shows `{value, max, label}` in the view. What a pool *means* is the game's.

## Locations

Locations come from `[locations.<id>]` definitions: `name`, `desc`, `exits`,
`tags` and `art`. They also hold mutable **state** components (`ctx.set_state`)
that persist. Moving between exits is core's `go` action; a game adds travel
rules with a `@guard("go")`.

If a location disappears from the data, entities standing there are moved to
`[settings.world] start` when loaded.

## Containers

Every player character gets the containers listed in
`[settings.world] containers`. Items move with effects: `give` (negative
removes), `take` (across containers in order), `transfer` (between entities or
containers; all items if none are given). Not having enough fails the whole
action with `items.not_enough`.

## Effects

| Effect | Builder | Emits |
|---|---|---|
| `Modify` | `ctx.modify(e, Comp, **changes)` | `component.changed` |
| `Attach` / `Detach` | `ctx.attach(e, comp)` / `ctx.detach(e, Comp)` | `component.changed` |
| `ChangeResource` | `ctx.resource(e, "hp", -5)` or `set=` | `resource.changed` |
| `Move` | `ctx.move(e, "gate")` | `entity.moved` |
| `Give` / `Take` / `Transfer` | `ctx.give(...)`, `ctx.take(...)`, `ctx.transfer(...)` | `items.changed` |
| `Spawn` / `Despawn` | `Spawn(entity)` / `Despawn(id)` | `entity.spawned` / `entity.despawned` |
| `Emit` | `ctx.emit("encounter", enemy="wolf")` | that event |
| `Journal` | `ctx.journal(e, key, **values)` | |
| `Message` | `ctx.notice(e, key)`, or `Message(payload, to=, location=)` | |
| `Schedule` | `ctx.schedule(seconds, "event", **data)` | that event, later |
| `SetState` | `ctx.set_state(location, comp)` | `location.changed` |

A game adds effects by subclassing `Effect` and implementing `apply(uow)`.

## Events

Core emits `entity.created`, `entity.spawned`, `entity.despawned`,
`entity.connected` and `entity.disconnected` (first and last connection),
`entity.moved`, `action.started`, `action.done`, `component.changed`,
`resource.changed`, `items.changed` and `location.changed`. Games and kits
emit their own (`encounter`, `entity.died`, ...).

## Time

- **Catch-up** is lazy: when an entity acts or is viewed, regen and
  `@catch_up` handlers run for the seconds since it was last touched.
- **Scheduled events** (`ctx.schedule`) are stored with the world and survive
  restarts.
- **World ticks** (`@every`) run from `World.tick`.

Inject a clock (`World(clock=...)`, or `FakeClock` in tests) to control time.

## Saves

`Store` is an interface over plain records. `SqliteStore` keeps one row per
entity (its components as JSON) and a key/value table for world state. Each
unit of work commits in one transaction.
