# The client

The server describes; the client draws. Everything a player sees comes in one
**view**, pushed over the WebSocket whenever it changes:

- `you`: name, resources (`{value, max, label}`), containers, journal.
- `scene`: the location (name, description, art key, tags), exits, who is
  present, recent chat.
- `affordances`: every thing the player can do right now.
- `systems`: each game system's own part.

## Affordances

An affordance is `{action, label, target, args, group, icon, enabled, reason}`.
Buttons, scene hotspots, menus and typed commands can all be generated from the
same list, so "anything you can tap, you can type" holds by construction.
Pressing one sends `{"type": "act", action, target, args}` (`actFor(a)` builds
it). Disabled ones carry the reason to show.

Typed text goes to the server as `{"type": "text", "text"}`. The server
matches a verb to an action and the rest to that action's affordances (`go
gate`), or treats plain text as room chat.

## Generated types

`axis-mundial/protocol` types the core envelope. A game's own shapes
(components, definitions, view models, action arguments) are generated from
its Python models:

```sh
python -m axis_mundial.typegen mygame.world:SYSTEMS -o client/src/lib/game-types.ts
```

Then narrow the view: `View<{ training: TrainingView }>`.

## Components

The npm package also ships `<SceneArt>`, `<Sheet>`, feed timing
(`liveLines`, `opacity`), `IdleWatcher` and avatar helpers. A full client
runtime (connection, store, default views) arrives in 0.4.0.

See the [client reference](../reference/client.md).
