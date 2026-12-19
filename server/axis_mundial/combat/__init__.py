"""Combat: two one-press systems over one technique catalog.

- `realtime` + `rt_session`: tick-queued global cooldown ("gcd", also called
  Flow). The default.
- `engine` + `session`: simultaneous beats ("beat").
- `ai`: NPC and auto-fill controllers for both.

The rule modules are pure (no clocks, no I/O); the session modules add the
asyncio clock and talk to one player through a `send` callback.
"""
