# HTTP and WebSocket protocol

Protocol version **2**. The server is authoritative: the client sends
intentions and renders what comes back. TypeScript types are in
[`axis-mundial/protocol`](client.md#protocol).

## Authentication

`POST /api/register` returns a bearer token. Send it as
`Authorization: Bearer <token>` on REST calls and as `?token=` on the
WebSocket. An unknown token gets `401` (REST) or close code `4401` (WebSocket).

## REST

| Method and path | Body | Returns |
|---|---|---|
| `GET /api/health` | | `{"ok", "version", "protocol"}` |
| `GET /api/content` | | `{"protocol", "items", "resources", "actions", "systems"}` |
| `POST /api/register` | `{"name"}` | `{"token", "id", "view"}` |
| `GET /api/view` | | the view |
| `POST /api/act` | `{"action", "target"?, "args"?}` or `{"text"}` | `{"ok", "reply", "view"}` |

A refused action returns `400` with `{"detail": "<message for the player>"}`.
Games add routes with `create_app(extend=fn(router, world))`.

## The view

```jsonc
{
  "protocol": 2,
  "you": {
    "id": "…", "name": "Ada", "kind": "character",
    "resources": { "hp": { "value": 60, "max": 60, "label": "Health" } },
    "containers": { "bag": { "bandage": 2 }, "haul": {}, "bank": {} },
    "journal": ["…the latest lines"], "journal_end": 17
  },
  "scene": {
    "id": "village", "name": "Village", "desc": "…", "art": "village",
    "tags": { "safe": true },
    "exits": [{ "id": "field", "name": "Field" }],
    "present": [{ "id": "…", "name": "Bo", "kind": "character" /* + system fields */ }],
    "chat": [/* recent chat messages */]
  },
  "affordances": [
    { "action": "go", "label": "Field", "target": "field", "args": {},
      "group": "travel", "icon": "", "enabled": true, "reason": "" }
  ],
  "instance": null,
  "systems": { "training": { "level": 1, "xp": 0 } }
}
```

While the viewer is in an [instance](../concepts/instances.md), `affordances`
holds only the world actions it allows (chat), and `instance` is:

```jsonc
{
  "id": "flow-12", "kind": "flow",
  "view": { /* the instance type's view for this viewer */ },
  "affordances": [
    { "action": "use", "label": "Strike", "target": null,
      "args": { "technique": "strike" }, "group": "offense", "icon": "",
      "enabled": true, "reason": "" }
  ],
  "outcome": null
}
```

Core systems add their parts under `systems`:

| key | when | shape |
|---|---|---|
| `groups` | always | `{"groups": [{id, type, label, name, role, roles, can: {invite, kick, promote}, chat, members: [{id, name, role, online}]}], "invites": [{group, name, type, label, by}]}` |
| `trade` | while trading | `{"id", "you": {id, name, items, ok}, "them": {...}}` |
| `shop` | at a shop (shop kit) | `{"id", "name", "currency", "sells": {item: {price, stock}}, "buys": {item: price}}` |

Send an instance affordance like any other (`act` with its `action`, `target`
and `args`).

## WebSocket `/ws?token=`

### Client → server

| type | fields | |
|---|---|---|
| `act` | `action`, `target`?, `args`?, `id`? | run an action |
| `text` | `text`, `id`? | a typed command, or room chat |
| `ping` | | answered with `pong` |

### Server → client

| type | fields | |
|---|---|---|
| `view` | `view` | on connect, and after anything that changed it |
| `message` | `id`, `at`, `kind`, `name`?, `text`, `location`?, `to`?, `group`?, `group_name`? | `kind`: `chat`, `whisper`, `ambient`, `notice`, `group` |
| `instance` | `id`, `at`, `kind`, `events`, `view`, `affordances`, `outcome`, `closed` | after every change inside the viewer's instance; the last has `closed: true` |
| `result` | `id`, `ok`, `error`?, `reply` | the answer to an `act` or `text` |
| `pong` | | |

Instance `events` are the type's own (`{"type", "tick", ...}`); a fight sends
them every tick. A player who reconnects mid-fight gets the instance in the
view and keeps receiving `instance` messages.

The first connection of a character emits `entity.connected`; closing the last
one emits `entity.disconnected` (a game can start an idle activity there).
