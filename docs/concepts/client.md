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

## The runtime

`Client` (from `axis-mundial/runtime`) is one reactive object per session.
It owns the connection and mirrors the server:

```ts
import { Client } from 'axis-mundial/runtime';

const client = new Client<MySystems>({ tokenKey: 'mygame.token' });
await client.boot();           // content, then the saved character (if any) and the socket
client.view;                   // the latest view; client.instance, client.affordances
client.feed;                   // chat, your journal lines, errors
await client.run('go gate');   // typed text
await client.press(affordance) // a button or hotspot
```

- **Connection.** REST for register, view and actions that wait for an
  answer (`act`); the WebSocket for pushes and fast presses (`send`).
  Reconnects with backoff and picks the view up again; a 401 logs out.
- **Store.** `view`, `content`, `instance`, `affordances`, `present`,
  `system(name)`. Instance messages update `view.instance` live, add to
  `events` (numbered, capped) and leave the closing message in `closed` for
  a results screen until `dismiss()`.
- **Feed.** Chat (each line once, history included), new journal lines
  (`kind: "journal"`), refusals and failed results (`kind: "error"`), and
  anything the game `push`es.
- **Commands.** `run(text)` presses the affordance the text names (its label,
  or a verb plus a target: `explore`, `east gate`, `go gate`,
  `use blood qi pill`); anything else goes to the server's parser (verbs, then
  room chat). The matcher is `matchCommand` in `axis-mundial/commands`.
- **Social.** `groups` and `trade` read the core systems' parts of the view;
  `groupSay(text)` talks to your group and `offer(items)` sets your side of a
  trade. Shops need no component: `<Affordances {client} group="shop" />`.
- **Listeners.** `on('view' | 'message' | 'instance' | 'closed' | 'error', fn)`
  for effects such as camera shakes on hits.

## Components

All take the `client` (or plain data) and ship plain default styles that a
game overrides with CSS, CSS variables (`--am-accent`, `--am-health`...) or
snippets:

| Component | Draws |
|---|---|
| `SceneLayers` | a scene's layers back to front (built-in `gradient`, `disc`, plus layer types the game registers), then the game's props |
| `Hotspots` | tappable spots on the art; an action hotspot shows only while you have that affordance |
| `Affordances` | buttons for a group of affordances (or a list) |
| `Feed` | the floating, fading feed with a history toggle |
| `Presence` | others here, floating portraits or a list |
| `CommandBar` | a text input that runs commands (`intercept` for a game's own) |
| `Groups` | your groups, members and invites, with the server's form, join, decline and leave buttons |
| `Trade` | the trade you are in: both offers, a picker for yours, Confirm and Cancel |
| `InstanceHost` | the view registered for the current instance kind |
| `kits/FlowFight`, `kits/Heatcraft` | default views for the two kits |
| `Sheet` | a bottom sheet for panels |

A game replaces any of them, or registers its own instance views:
`<InstanceHost {client} views={{ breath: BreathView, flow: MyStaging }} />`.

See the [client reference](../reference/client.md).
