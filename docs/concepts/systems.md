# Systems

A game is a list of systems handed to `World`:

```python
world = World([Explore(), LootKit(), Haul(), Cultivation(), Meditation()], DATA, store=store)
```

Core's own systems (`world`: locations, items, movement; `social`: chat) are
always added first. Systems can name others they need in `depends`; a missing
one fails at startup.

## What a system declares

| Class attribute / method | What it is |
|---|---|
| `name` | Unique name (default: the class name in snake case). Used for settings, views and `depends`. |
| `components` | `Component` classes it stores on entities or locations. |
| `definitions` | Content kinds it reads: `{"recipes": RecipeDef}`. A kind can be redeclared with a subclass to add fields (e.g. a game's `ItemDef`). |
| `settings` | A `Settings` model, read from `[settings.<name>]`. Available as `self.config`. |
| `texts` | Default player-facing templates by key. Data `[text]` overrides them. |
| `resources()` | The `ResourceSpec`s it owns. |
| `validate(content)` | Extra content checks; return a list of problems. |
| `setup()` | Called once after the world is built. |
| `view(ctx)` | Its part of the viewer's view, under `view["systems"][name]`. |
| `presence(ctx, entity)` | Fields it adds to an entity's entry in others' scenes. |
| `content_view()` | Static data for `/api/content`. |
| `view_model` | A Pydantic model typing `view()`, for TypeScript generation. |

## Taking part: the decorators

Every method that changes the world returns a list of [effects](world.md#effects)
(or `None`).

### `@action`

```python
@action("train", group="scene", requires=Requires(tags={"training": True}, costs={"stamina": 5}))
def train(self, ctx):
    return [ctx.modify(ctx.actor, Experience, xp=ctx.actor.require(Experience).xp + 5)]
```

| Argument | |
|---|---|
| `name` | The action id (on the wire, in text keys). Unique across systems. |
| `label`, `group`, `icon` | How clients present it. |
| `verbs` | Words that trigger it as a typed command (default: the name). |
| `args` | A Pydantic model the client's `args` are validated against (`ctx.args`). |
| `requires` | `Requires(tags=, no_tags=, costs=, items=, cooldown=)`: declarative checks; costs are paid automatically. |
| `affordance` | Offer one button when it takes no target (default). |
| `text_arg` | For typed commands, put the rest of the line in this argument. |

Three decorators attach to an action:

- `@spec.check`: `fn(self, ctx)` raises `Refuse(key, **values)` to refuse.
- `@spec.affordances`: `fn(self, ctx) -> list[Affordance]`, e.g. one button per exit.
- `@spec.parse`: `fn(self, ctx, rest) -> (target, args)` for typed commands.

`ctx.target` and `ctx.args` hold what the client sent. Refusals for the place
(`Requires.tags`, or raising `NotHere`) **hide** the affordance; other refusals
grey it out with the reason.

### `@guard`

```python
@guard("go", "explore")
def _not_while_fighting(self, ctx):
    if ctx.actor.get(InFight):
        raise Refuse("You are fighting!")
```

Vetoes any system's actions (`"*"` for all). Guards run for affordances too.

### `@on`

```python
@on("entity.moved")
def _bank(self, ctx, ev):
    ...
```

Reacts to an [event](world.md#events). `ctx.actor` is the event's actor.
Handlers may emit more events; a runaway chain stops at depth 16.

### `@catch_up`

```python
@catch_up
def _meditate(self, ctx, entity, seconds):
    if entity.get(Meditating):
        return [ctx.modify(entity, Cultivation, progress=...)]
```

Credits time passing: called before any action by the entity and before its
view is built, with the seconds since it was last brought up to date. Offline
progress is just a long catch-up.

### `@every`

```python
@every(60)
def _weather(self, ctx):
    return [ctx.set_state("harbour", Weather(kind="rain"))]
```

A world-level tick (no actor), run by `World.tick`, which the app calls every
`[settings.world] tick_seconds`.

## The context

Resolvers, checks, handlers and views get a `Context`:

- reading: `ctx.actor`, `ctx.location`, `ctx.entity(id)`, `ctx.here()`,
  `ctx.max(e, "hp")`, `ctx.content`, `ctx.rng`, `ctx.now`, `ctx.text(key)`.
- building effects: `ctx.modify`, `attach`, `detach`, `resource`, `move`,
  `give`, `take`, `transfer`, `emit`, `journal`, `notice`, `schedule`,
  `set_state`.
- `ctx.reply(**data)`: extra data returned to the client that acted.

Building an effect changes nothing. Return it.
