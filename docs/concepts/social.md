# Social layer

Core's `social` system scopes everything to a location. There is no world chat.

- **Room chat**: the `say` action (or any typed text that isn't a command).
  Everyone online in the location hears it; the last `[settings.world]
  chat_history` lines are in the view's `scene.chat`.
- **Whispers**: `whisper` (`w Bo meet me at the gate`). The listener must be in
  the same location. Sender and listener both get the line.
- **Ambient lines**: "Ada arrives.", "Ada leaves.", "Ada fades from view." for
  connections and moves, sent to the location (not to the one moving).
- **Presence**: the view's `scene.present` lists NPCs and online players in the
  location. Systems add fields with `System.presence`.

Chat lines are `{"type": "message", "kind": "chat" | "whisper" | "ambient" | "notice", ...}`
messages on the WebSocket. Every text is a key you can override in `[text]`
(`social.arrives`, `chat.nobody`, ...).

## Groups

Parties, guilds and sects are one machinery: the core `groups` system. The
game's data names the types and their rules, and core keeps membership,
roles, invites, group chat and persistence.

```toml
[group_types.party]
name = "Party"
roles = ["leader", "member"]   # highest first
max_members = 4
exclusive = true               # one party each
```

Players form groups (`group_create`, offered per type with
`player_created = true`), invite people standing with them (`group_invite`),
answer invites (`group_join`, `group_decline`), leave (`group_leave`), remove
members (`group_kick`) and change roles (`group_role`) when their role allows
it. `g <text>` (the `group_say` action) talks to the group wherever its
members are: these are `message`s with `kind: "group"`, `group` and
`group_name`. When the top role leaves, the next highest member inherits it;
an empty group disbands unless its type sets `keep_empty`.

Systems use groups through effects and reads on the context:

```python
make = ctx.create_group("sect", founder, name="Azure Peak")
return [make, ctx.set_group_state(make.id, Treasury(spirit_stones=0))]

for g in ctx.groups(ctx.actor, "party"):              # read
    sides = {"party": list(g.members)}                 # e.g. open a fight for all
```

What a role may do beyond inviting, removing and promoting (spend a treasury,
start a dungeon) is the game's rule: check `group.role(actor_id)` in its
actions. Events: `group.created`, `group.joined`, `group.left` (`reason`:
`left`, `kicked`, `disbanded`), `group.role`, `group.disbanded`,
`group.changed`. The viewer's groups and invites are in `view.systems.groups`.

## Trades

The core `trade` system swaps items between two players in the same place,
atomically. One player opens a trade (`trade`, offered as "Trade with Bo"),
each sets what they give (`trade_offer` with `{"items": {...}}`), and when
both have pressed `trade_confirm` the items change hands in one unit of work,
re-checked as they move. Changing an offer clears both confirmations;
`trade_cancel`, walking away or going offline ends it. Currency is just an
item. `[settings.trade]` picks the container (`bag`) and can turn trading off.
The open trade is in `view.systems.trade`; each side gets a `trade.done` event.

NPC shops are the [shop kit](kits.md#shop-axis_mundialkitsshop).
