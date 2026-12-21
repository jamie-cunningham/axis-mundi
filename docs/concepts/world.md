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

### Runtime locations

A location with `template = true` is a pattern. `ctx.open_location(template,
...)` makes a copy with its own id and state (a dungeon run for one party, a
camp, a player's room); the id is chosen when you build the effect, so you can
move people in alongside it:

```python
room = ctx.open_location("crypt", name="The Crypt", return_to="gate")
return [room, *(ctx.move(m, room.id) for m in party.members)]
```

An **ephemeral** runtime location (the default) is removed once no player is
online in it, after `[settings.world] place_grace` seconds. Removing one
(`ctx.close_location(id)`, or the sweep) moves players there to its
`return_to` location and despawns NPCs there. Runtime locations survive
restarts. Events: `location.created` and `location.removed` (data:
`template`; the event's `location` is the id). Populate a new one from a
`@on("location.created")` handler.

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
| `Spawn` / `Despawn` | `ctx.spawn(kind, name, location, components)` / `ctx.despawn(e)` | `entity.spawned` / `entity.despawned` |
| `Emit` | `ctx.emit("encounter", enemy="wolf")` | that event |
| `Journal` | `ctx.journal(e, key, **values)` | |
| `Message` | `ctx.notice(e, key)`, or `Message(payload, to=, location=)` | |
| `Schedule` | `ctx.schedule(seconds, "event", **data)` | that event, later |
| `SetState` | `ctx.set_state(location, comp)` | `location.changed` |
| `OpenLocation` / `CloseLocation` | `ctx.open_location(...)` / `ctx.close_location(id)` | `location.created` / `location.removed` |
| group effects | `ctx.create_group`, `join_group`, `leave_group`, `set_role`, `disband`, `set_group_state` | `group.*` (see [Social](social.md#groups)) |
| `Draw` / `Release` / `Shift` | `ctx.draw(...)`, `ctx.release(...)`, `ctx.shift(...)` | `ledger.*` |
| `SetMark` | `SetMark(id, flag=, unflag=, counter=, add=)` | `mark.changed` |

A game adds effects by subclassing `Effect` and implementing `apply(uow)`.

## Events

Core emits `entity.created`, `entity.spawned`, `entity.despawned`,
`entity.connected` and `entity.disconnected` (first and last connection),
`entity.moved`, `action.started`, `action.done`, `component.changed`,
`resource.changed`, `items.changed`, `location.changed`, `location.created`
and `location.removed`, plus the group, ledger, trade and mark events
described with those features. Games and kits emit their own (`encounter`,
`entity.died`, ...).

## NPCs and controllers

NPCs are entities without a login. A `Mind` component names a controller a
system registers (`System.controllers = {"wander": Wander}`); about every
`Mind.every` seconds the world calls its `think(ctx, npc)` and submits the
action it returns through the same pipeline a player's tap goes through, so
NPCs obey every requirement, cost and guard. The same `Controller` class
answers `decide(inst, seat)` inside instances, so one brain can walk the woods
and fight: pass `world.controller(npc)` to `open_instance`.

```python
@dataclass
class Wander(Controller):
    radius: int = 1

    def think(self, ctx, npc):
        exits = ctx.loc(npc.location).exits
        return ("go", ctx.rng.choice(exits), {}) if exits else None
```

Curated NPCs come from `[npcs.<id>]` data and exist from the first boot, with
the entity id `npc-<id>` (`npc_id(id)`); `respawn` brings one back that many
seconds after it is despawned. Spawn others at runtime with
`ctx.spawn(kind, name, location, components=[Mind(controller="wander")])`.
Keep an NPC's memory (impressions of players, a schedule) in its components.

## Ledgers

A ledger is a conserved quantity: `[ledgers.<id>] total = 1000`. Holders (any
id: an entity, a group, a location) draw from the free pool
(`ctx.draw(ledger, holder, amount)`, failing when it is dry unless
`partial=True`), release back (`ctx.release`) and pass holdings on
(`ctx.shift(ledger, from, to)`). When an entity is despawned its holdings
return to the pool. Read them with `ctx.held(ledger, holder)` and
`ctx.free(ledger)`. What a holding means (power, spawn rights) is the game's
rule, so a zero-sum economy of NPC power is a ledger plus a few handlers.

## Triggers

Small reactions and quest steps are data: `[triggers.<id>]` with `on` (an
event), `if` (conditions on the event's actor) and `then` (effects on that
actor), optionally `once`. Flags and counters for progress live in the
`Marks` component. See `axis_mundial.triggers` for the grammar; anything more
involved is a system with an `@on` handler.

```toml
[triggers.first_pelt]
on = "items.changed"
if = [{ data = { item = "pelt" } }]
then = [{ journal = "quest.pelt" }, { counter = "pelts", add = 1 }]
once = true
```

## Time

- **Catch-up** is lazy: when an entity acts or is viewed, regen and
  `@catch_up` handlers run for the seconds since it was last touched.
- **Scheduled events** (`ctx.schedule`) are stored with the world and survive
  restarts.
- **World ticks** (`@every`) run from `World.tick`, which also lets NPC
  controllers think and sweeps empty ephemeral locations.

Inject a clock (`World(clock=...)`, or `FakeClock` in tests) to control time.

## Saves

`Store` is an interface over plain records. `SqliteStore` keeps one row per
entity (its components as JSON) and a key/value table for world state
(location state, jobs, groups, trades, ledgers, runtime locations). Each unit
of work commits in one transaction. A system can keep its own world-level
JSON state under a key with `uow.state(key)` inside an effect, and read it
with `ctx.state(key)`.
