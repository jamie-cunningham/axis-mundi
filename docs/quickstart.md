# Quickstart

This page builds a complete, if tiny, game: a village with a training yard, a
field with herbs and rats, levels and XP, health and stamina. It's one Python
file and one TOML file. The full source is in
[`examples/quickstart/`](https://github.com/jamie-cunningham/axis-mundial/tree/main/examples/quickstart),
and the engine's test suite plays it on every change.

## 1. Install

```sh
mkdir mygame && cd mygame
uv init --package --name mygame   # or a plain virtualenv
uv add axis-mundial
```

axis-mundial needs Python 3.12 or newer. It brings FastAPI, Pydantic and
Uvicorn with it.

## 2. Describe the world in data

Content lives in TOML files in one folder (any file names). Each table is a
definition (`[locations.village]`), a system's settings (`[settings.explore]`)
or text overrides (`[text]`).

```toml
--8<-- "examples/quickstart/data/world.toml"
```

- `locations` and `items` are core's definition kinds. `explore_tables` and
  `loot_tables` come from the kits this game uses.
- `tags` are the game's own properties. Core gives them no meaning: the haul
  kit banks your pack in `safe` places, the explore kit reads `explore`, and
  this game's `train` action needs `training`.
- The loader checks every reference (an exit, an item in a table) and every
  field, and refuses to start on a typo.

## 3. Write the game

A game is a list of systems. This one has its own `Training` system plus three
kits.

```python
--8<-- "examples/quickstart/game.py"
```

What each part does:

- **`Experience`** is a component: typed data stored on a character, saved and
  migrated by the engine.
- **`resources()`** declares the pools. Core clamps them to 0..max, credits
  regen for time passed (online or offline) and shows them in the view.
- **`@on("entity.created")`** runs when a character is made: starting items, a
  welcome line.
- **`@action("train", ...)`** is something a player can do. `Requires` checks
  the place and pays the stamina; the method returns **effects**. It never
  mutates anything itself, so the action happens completely or not at all.
- **`@on("encounter")`** handles the event the explore kit's table emits. Here
  it is a one-line fight; a real game would open a fight instance (see the
  Flow kit).
- **`view()`** adds this system's part to the player's view.

## 4. Run it

```sh
uv run uvicorn game:app --reload
```

Then, in another terminal:

```sh
curl -s -XPOST localhost:8000/api/register -H 'content-type: application/json' \
  -d '{"name":"Ada"}'
# -> {"token": "...", "id": "...", "view": {...}}

curl -s -XPOST localhost:8000/api/act -H "authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -d '{"action":"train"}'
curl -s -XPOST localhost:8000/api/act -H "authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -d '{"text":"go field"}'
```

The view's `affordances` list says what the player can do right now, so a
client can draw every button, hotspot and typed command from it. See the
[protocol](reference/protocol.md).

## 5. Test it

```python
from axis_mundial.testing import FakeClock, Player, make_world

def test_training():
    world = make_world([Explore(), LootKit(), Haul(), Training()], DATA, clock=FakeClock())
    ada = Player.join(world, "Ada")
    assert ada.act("train").ok
    assert ada.view()["systems"]["training"]["xp"] == 5
```

## Next

- [Concepts](concepts/index.md): how the pieces fit together.
- [Systems](concepts/systems.md): every way a system takes part.
- [Kits](concepts/kits.md): explore, loot and haul in detail.
