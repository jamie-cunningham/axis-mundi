# Games and extension points

A game is a subclass of [`Game`][axis_mundial.game.Game] plus a subclass of
[`Character`][axis_mundial.character.Character], a data folder, and optionally
some routes.

## The character record

```python
@dataclass
class Hero(Character):
    level: int = 1
    xp: int = 0
```

`Character` holds what every game has:

| Field | Meaning |
|---|---|
| `id`, `name`, `token` | identity and the bearer token the client sends |
| `hp`, `energy` | the two combat pools. Maximums come from `stats()`. `energy = -1` means "not set yet". |
| `location` | current zone id |
| `inventory` | banked items (safe) |
| `haul` | carried items, banked on reaching a safe zone, lost on a wild death |
| `kit`, `mastery` | known actions; use counts per action (damage grows with use) |
| `last_tick` | when idle catch-up last ran |
| `auto_fill`, `combat_mode` | combat preferences |
| `log`, `log_count` | the personal journal (last 30 lines) and a running count |

Records are saved as JSON blobs. A field you add later loads with its default
from old saves, and unknown keys are dropped. To rename a key, override
`migrate`:

```python
@classmethod
def migrate(cls, d: dict) -> dict:
    d = super().migrate(d)
    if "exp" in d:
        d["xp"] = d.pop("exp")
    return d
```

## Stats: the progression provider

```python
def stats(self, p: Hero) -> Stats:
    return Stats(hp=50 + 10 * p.level, energy=30, power=1.0 + 0.1 * p.level,
                 title=f"Level {p.level}")
```

`stats()` is the only required hook. The engine calls it for pool maximums,
for fight setup, for respawn health and for presence titles, so it should be
cheap and pure. How a game progresses (levels, classes, realms, gear) is
entirely behind this function.

`power` scales damage both ways: `damage = base × attacker.power ÷ defender.power`.

## Every hook

| Hook | Called when | Default |
|---|---|---|
| `stats(p)` | constantly | **required** |
| `new_character(name)` | registration | full pools, starting kit, start zone. Call `super()` and add gear or a welcome line. |
| `tick(p, now)` | before every action and state read | sets `last_tick`, fills an unset energy pool. Add regen and offline progress; call `super()` or set `p.last_tick` yourself. |
| `on_active(p)` | the character starts active play (travel, explore, craft, dying) | nothing. Use it to end an idle activity. |
| `on_death(p, summary)` | after the engine's death rules (haul loss, respawn, respawn hp) | nothing. Add penalties; put anything the client should show into `summary`. |
| `death_text(p, summary)` | the journal line for a death | "You fall. You wake in ..." |
| `on_offline(p)` | the character's last WebSocket closed | `False`. Return `True` if you changed state (presence is re-sent). |
| `extra_state(p)` | building `state()` | `{}`, merged over the engine's fields |
| `extra_presence(p)` | building a presence entry | `{}` |
| `extra_content()` | building `GET /api/content` | `{}` |
| `apply_item(p, use)` | an item is used | `heal` and `energy`. Call `super()` and handle your own keys. |

Engine methods your routes can call: `state`, `save`, `travel`, `explore`,
`start_combat`, `use_item`, `craft_start`, `craft_tend`, `chat`, `whisper`,
`fmt` (a bag as text), and the guards `_not_fighting` and `_in_safe_zone`.
Raise [`GameError`][axis_mundial.game.GameError] with a player-facing message
to refuse a request: the app turns it into a `400` with `{"detail": message}`.

## Routes

```python
def routes(router: APIRouter, deps: Deps) -> None:
    @router.post("/api/train")
    def train(p: Hero = Depends(deps.player), game: MyGame = Depends(deps.game)):
        return game.train(p)

app = create_app(make_game, title="My Game", static_dir="client/build", extend=routes)
```

`deps.player` resolves the bearer token to the live character (or returns
`401`), and `deps.game` is the running game. Pass `game=` in place of
`make_game` in tests to inject a game built with a fake clock and a seeded rng.

## Testing a game

```python
game = MyGame(load_content(DATA), Store(":memory:", Hero),
              clock=fake_clock, rng=random.Random(0),
              tick_seconds=0.002, beat_seconds=0.05)   # fast combat clocks
client = TestClient(create_app(game=game, extend=routes))
```

The engine's own `server/tests/conftest.py` is a working example.
