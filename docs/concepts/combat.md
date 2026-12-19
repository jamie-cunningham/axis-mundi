# Combat

Combat is real time and **one press**: pressing a technique uses it, with no
separate select-then-commit. Two systems share one technique catalog:

- **Flow** (`mode = "gcd"`, the default): tick-queued global cooldown.
- **Beat** (`mode = "beat"`): simultaneous beats.

A player can switch per fight (`POST /api/combat_mode`). Both are
controller-agnostic: a side is a player, an NPC brain or auto-fill, and the
rules don't care which, which keeps PvP open.

## Shared ideas

**Energy.** Each fighter has hp and energy. Actions `cost` energy and may
`gain` it. Fights use the character's persistent pools, so a fight that drains
you leaves you drained. Name the pool for players with `[combat] energy_name`.

**Range.** A fight has one shared range band, `near` or `far`, starting at
`[combat] start_range`. An attack lands only if the current range is in its
`reach` (default `["near"]`). Actions with `move` change the range when they
fire, *before* hits resolve, so a dash can close and strike in one press, and
a step back makes a strike whiff. If both sides move opposite ways at once,
the range holds.

**Kinds.** Every action has a `kind`. Defenses and AI work on kinds:

| kind | role |
|---|---|
| `strike` | quick hit. Usually `interrupts`. |
| `technique` | a heavier attack, usually with a cast bar (Flow) or `windup` (Beat) |
| `guard` | a defense window: multiplies incoming damage by `defense.<kind>`, can punish with `on_defend` |
| `evade` | an avoidance window, e.g. `defense = { technique = 0.0 }`, often `airborne` |
| `feint` | fakes another action (`disguise`) and `baits` a reaction into a status |
| `move` | repositioning |
| `recover` | regain energy (`gain`), or flee (`flee_chance`) |

**Damage** = `damage × defense multiplier × status multipliers ×
attacker.power ÷ defender.power × mastery`, where mastery adds 1% per 5 uses
of that action (up to +25%). Flow also multiplies by `[gcd] damage_scale`.

**Statuses** are data too: `damage_taken_mult` (e.g. Exposed takes 1.5×) and
`forced_pass` (Staggered can't act, and loses any cast).

## Flow (gcd)

The server resolves on a short tick (`[gcd] tick_seconds`, 0.5 s by default).

- A press is queued. On the next tick, if the fighter is free (not recovering,
  casting or staggered) and the action is usable (enough energy, off its own
  `cooldown`), it starts. A press made while busy waits up to
  `buffer_seconds`, and the newest press replaces older ones.
- Starting pays the cost and sets **recovery**, the global cooldown
  (`recovery`, default `[gcd] default_recovery`): heavier moves cost more tempo.
- `cast > 0` shows a **cast bar** the opponent can read: interrupt it (an
  `interrupts` hit), parry it, or dodge its release. `uninterruptible` casts
  must be dodged or parried; `fragile` casts break on any damage.
- Defensive actions open a window for `active` seconds. Time it to cover the
  opponent's release.
- A feint's cast bar shows its `disguise` to the opponent. If they answer with
  a kind listed in `baits`, they take that status.
- Energy regenerates at `[gcd] energy_regen` per second.

Order inside one tick: expire statuses and windows → start queued actions →
release finished casts → movement → hits and reactions → baits → energy and
flee rolls. Every tick returns events (`use`, `cast`, `release`, `hit`,
`miss`, `evade`, `parry`, `interrupted`, `baited`, `feint`, `fizzle`, `range`,
`fled`, `flee_failed`) for the client to animate.

## Beat

Each beat opens a window (`[beat] default_seconds`, or the enemy's
`beat_seconds`). Both sides press one action. The beat resolves when both have
pressed or the window ends, and not pressing is a pass (+`[beat] pass_gain`
energy). Once you press, the opponent sees your action's coarse `posture`, not
the action itself. Actions with `windup` channel for that many beats, showing
their `tell`, and a landed interrupting strike cancels the channel.

## AI

NPCs play by the player's rules and see only what a player sees: cast bars
(which may be feints), postures, range and statuses. An enemy's `ai` table
tunes its temperament:

| field | meaning |
|---|---|
| `weights` | base preference per action id |
| `read` | 0..1 chance to recognise and answer what it sees |
| `react` | Flow: `[min, max]` ticks before it answers a cast bar |
| `pace` | Flow: chance per free tick to start something |
| `bluff` | extra appetite for feints |
| `commit` | Beat: `[min, max]` fraction of the window before it presses |

The brains reason about action *kinds* and data fields (`interrupts`,
`defense`, `reach`, `move`), never about names or posture text, so they work
with any kit. A player's optional **auto-fill** uses the same brains with the
weak profiles in `[auto_fill.gcd]` and `[auto_fill.beat]`.

## Running a fight

`Game.explore` starts fights from encounters. Your own code can call
`game.start_combat(p, enemy_id)`. The session runs as an asyncio task, sends
`combat_start` and then `combat_tick` (Flow) or `beat_start`/`beat_result`
(Beat) to the player's sockets, and when it ends the engine applies the
result (pools, loot to haul, or death) and sends `combat_end`.

For simulations and balance tests, drive the pure rules directly:
`Fight(a, b, content).step()` for Flow, `resolve_beat(a, b, choice_a, choice_b, content, rng)`
for Beat, or `RtCombatSession.tick()` with two brains. See
[`axis_mundial.combat`](../reference/python/combat.md).
