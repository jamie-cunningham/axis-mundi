# Social layer

Everything social is scoped to the scene a player is standing in. There is no
world chat.

- **Room chat**: heard by everyone online in the same zone. Each zone keeps the
  last 40 lines, replayed (`chat_history`) when you arrive or reconnect.
- **Whispers**: private, and room-scale: the listener must be in the same zone.
  The sender gets a copy.
- **Presence**: each player is sent the list of people in their zone, plus an
  online total. Entries carry `name`, `zone`, `where`, `title`, `fighting`, and
  whatever `extra_presence` adds (xianxia-game adds `meditating`).
- **Ambient lines**: "X arrives." / "X leaves." / "X fades from view." for the
  zone, not stored.
- **System lines**: `game.hub.say(zone, "Heaven and Earth", text, system=True)`
  for announcements to a scene.

The [`Hub`][axis_mundial.hub.Hub] learns where players are from
`Game.presence` and notices moves on its own (`refresh()`, which the app calls
after actions), so game rules never have to tell it. Combat events go only to
the fighter's own connections.

Message shapes are in the [protocol reference](../reference/protocol.md#chat).
