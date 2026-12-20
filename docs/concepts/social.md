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
