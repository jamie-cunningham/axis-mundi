# Instances

An **instance** is a bounded activity with its own state and clock: a fight,
a crafting batch, a breathing exercise, a dungeon run. Core runs the
lifecycle; the instance type (from a kit or the game) supplies the rules.

```mermaid
flowchart LR
  A[action or handler] -->|OpenInstance effect| O[open: Instance.open]
  O -->|commits with the action| R[run]
  R -->|member command| ACT[Instance.act]
  R -->|tick_seconds clock| STEP[controllers, then Instance.step]
  ACT --> R
  STEP --> R
  R -->|outcome set| C[close: Instance.close]
  C -->|one unit of work| W[world + instance.closed]
```

## Opening

Any resolver or handler returns the effect:

```python
return [ctx.open_instance("tally", {"players": [ctx.actor.id]}, goal=3)]
```

`sides` maps a side name to member entity ids; keyword arguments become
`inst.params`. `Instance.open(ctx)` reads the world and returns effects that
commit **with the opening action** (taking ingredients, for example). If any
member is already in an instance, the effect fails with `instance.busy` and
nothing happens.

## Running

Everything inside an instance happens **in memory**: no store write per
command or tick. That is what makes real-time fights cheap.

- A member's command (`{"type": "act", "action": "use", "args": {...}}`) is
  routed to `Instance.act(seat, command, target, args)` when the action is one
  of the type's `commands`. Raise `Refuse` to reject it.
- A member may still use the world actions in `allows` (`say` and `whisper`
  by default). Everything else is refused with `instance.locked`.
- Typed text is matched against the instance's affordance labels first, so
  "strike" presses the Strike button.
- Types with `tick_seconds` get `step()` on a fixed clock. The app checks the
  clock every 50 ms; tests use `run_for(world, clock, seconds)`.
- After every change, each member gets an `instance` message with the events
  they may see (`Instance.visible`) and their own view and affordances.

Time inside an instance is not caught up: a member's regen and `@catch_up`
handlers don't run for it. When the instance closes, the members' clocks
restart from that moment. A type that runs alongside idle progress (a
breathing exercise during meditation) sets `catch_up = True`: catch-up keeps
running while inside, and is credited once more when it closes. Its
`@catch_up` handlers can read the instance with `ctx.instance(entity)`.

## Seats and controllers

Everyone who acts has a **seat**. Member entities sit in seats named by their
entity id; an instance may add seats for things that aren't entities, like a
foe made from a definition. A seat may have a `Controller`:

```python
class Adder(Controller):
    def decide(self, inst, seat):
        return ("add", None, {"n": 1})   # or a bare command name, or None
```

Core asks every controller for a command before each step (or after each
member command, for instances without a clock) and sends it through the same
`act` as a player's. That is why player-versus-NPC, player-versus-player and
auto-play are one code path.

## Closing

Set `self.outcome` (any string) to close. A world action or handler may set
it too (`ctx.instance(actor).outcome = "stopped"`, for an action listed in
`allows`): the instance closes as soon as that action commits. `Instance.close(ctx)` returns
effects applied in **one unit of work**: resources written back, items
given, a defeat event. Core then emits `instance.closed` for each member with
`{"instance", "type", "outcome"}` and sends the last `instance` message
(`closed: true`); a fresh view follows.

- `idle_seconds`: an instance with no member command for that long closes as
  `"abandoned"`.
- An exception inside an instance closes it as `"error"`.
- A restart closes instances that were open as `"abandoned"`, without their
  result, and calls the type's `recover(ctx, record)` so a game can refund
  what `open` took.

## Writing an instance type

```python
class Tally(Instance):
    commands = ("add",)
    idle_seconds = 60

    def open(self, ctx):
        self.count = 0

    def act(self, seat, command, target, args):
        self.count += int(args.get("n", 1))
        self.emit("added", by=seat)
        if self.count >= self.params["goal"]:
            self.outcome = "done"

    def view(self, viewer):
        return {"count": self.count}

    def affordances(self, viewer):
        return [Affordance("add", "Add one", args={"n": 1})]

    def close(self, ctx):
        return [ctx.give(m, "bag", "coin", self.count) for m in self.members]


class Tallies(System):
    instances = {"tally": Tally}
```

Read the registering system's settings with `self.config`, text with
`self.text(key)`, the world's random source with `self.world.rng`.
