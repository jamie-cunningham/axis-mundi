# HTTP and WebSocket protocol

The server is authoritative: the client sends intentions and renders what
comes back. TypeScript types for everything here are in
[`axis-mundial/protocol`](client.md#protocol).

## Authentication

`POST /api/register` returns a bearer token. Send it as
`Authorization: Bearer <token>` on REST calls and as `?token=` on the
WebSocket. An unknown token gets `401` (REST) or close code `4401` (WebSocket).

A refused action (bad target, mid-fight, missing items...) returns `400` with
`{"detail": "<message for the player>"}`.

## REST

Every action returns the full **state** (below) unless noted.

| Method and path | Body | Returns |
|---|---|---|
| `GET /api/health` | | `{"ok": true}` |
| `GET /api/content` | | static labels: `energy_name`, `actions`, `statuses`, `items`, `recipes`, `crafting`, + `extra_content()` |
| `POST /api/register` | `{"name"}` | `{"token", "state"}` |
| `GET /api/state` | | state |
| `POST /api/travel` | `{"to": zone_id}` | state |
| `POST /api/explore` | | `{"event": {"kind", "text", "enemy"?}, "state"}` |
| `POST /api/use` | `{"item": item_id}` | state |
| `POST /api/auto_fill` | `{"on": bool}` | state |
| `POST /api/combat_mode` | `{"mode": "gcd" \| "beat"}` | state |
| `POST /api/craft/start` | `{"ingredients": {item: qty}}` | state |
| `POST /api/craft/tend` | `{"move": "raise" \| "hold" \| "lower"}` | `{"batch", "result", "state"}`. `result` is set on the last turn: `{"item", "name", "qty", "good", "steps"}`. |

Games add their own routes with `create_app(extend=...)`.

### State

```jsonc
{
  "id": "…", "name": "Ada", "title": "Level 2",
  "hp": 61, "max_hp": 70, "energy": 30, "max_energy": 34, "power": 1.1,
  "location": { "id": "field", "name": "…", "risk": "wild", "desc": "…", "band": "",
                "features": [], "exits": [{ "id": "village", "name": "…" }] /* + zone extras */ },
  "inventory": { "bandage": 1 }, "haul": { "herb": 2 },
  "kit": ["jab", "…"], "mastery": { "jab": 12 },
  "auto_fill": false, "combat_mode": "gcd",
  "log": ["…last 12 journal lines"], "log_end": 57,
  "combat": null,        // the combat view while fighting
  "crafting": null       // the batch while crafting
  /* + extra_state() fields */
}
```

## WebSocket `/ws?token=`

### Client → server

| type | fields | |
|---|---|---|
| `chat` | `text` | room chat in your zone |
| `whisper` | `to` (name), `text` | room-scale private message |
| `use` | `action` | **one press** in the current fight |
| `select` / `commit` | `action` | the older two-step Beat protocol (still accepted) |
| `ping` | | answered with `pong` |

### Server → client

| type | fields | when |
|---|---|---|
| `state` | `state` | on connect, and after a fight ends |
| `presence` | `players: [{id, name, zone, where, title, fighting, …}]`, `online` | whenever anyone connects, moves or acts |
| `chat_history` | `zone`, `messages` | on connect and on arriving in a zone |
| `chat` | `message` | a room line, whisper, ambient line or notice |
| `combat_start` | `combat` | a fight began |
| `combat_tick` | `events`, `combat` | Flow: every tick |
| `beat_start` | `combat` | Beat: a new beat window |
| `posture` | `posture` | Beat: the foe pressed something |
| `beat_result` | `result`, `combat` | Beat: a beat resolved |
| `combat_end` | `summary: {outcome, enemy, loot, lost?, …}` | the fight ended. `outcome` is `victory`, `defeat` or `fled`. Games may add fields in `on_death`. |
| `pong` | | |

### Chat

```jsonc
{ "id": 42, "kind": "chat",   // chat | system | whisper | ambient | notice
  "name": "Ada", "text": "hello", "zone": "village", "to": "Bo" /* whispers */, "at": 1797711000.0 }
```

### Combat view (Flow)

```jsonc
{
  "mode": "gcd", "id": "…", "tick": 12, "tick_seconds": 0.5, "range": "near",
  "me":  { "name", "hp", "max_hp", "energy", "max_energy", "statuses": { "exposed": 1.5 },
           "cast": { "action", "name", "tell", "total", "left", "uninterruptible" } | null,
           "defending": "block" | null, "airborne": false,
           "ready_in": 0.5, "recovery": 1.0, "cooldowns": { "lunge": 2.5 }, "queued": null },
  "foe": { /* same, without the private timers, plus "desc" and "id" */ },
  "available": ["jab", "block"], "locked": false, "auto_fill": false
}
```

The foe's cast shows a feint's **disguise**, never the real action, until it
releases. Flow events: `{id?, t, side: "me" | "foe" | null, type, action?,
damage?, status?, range?, from?}` with `type` one of `use`, `cast`, `release`,
`hit`, `miss`, `evade`, `parry`, `interrupted`, `baited`, `feint`, `fizzle`,
`range`, `fled`, `flee_failed`.

### Combat view (Beat)

Like Flow, with `beat`, `window`, `deadline_in`, `foe_posture`, `selection`
and `committed` in place of the tick fields. Fighters carry `tell`
(`{action, name, text, releases_in}`) while channeling. A `beat_result` holds
`{beat, me, foe, early, range}`, where each side is `{action, category,
airborne, whiffed, damage_dealt, damage_taken, interrupted, fled, notes}`.
