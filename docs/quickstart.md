# Quickstart

This page builds a complete, if tiny, game: a village with a training yard, a
field full of giant rats, levels and XP, bandages, and a salve you craft at a
workbench. It's one Python file and four TOML files. The full source is in
[`examples/quickstart/`](https://github.com/jamie-cunningham/axis-mundial/tree/main/examples/quickstart),
and the engine's test suite plays it on every change, so it stays working.

## 1. Install

```sh
mkdir mygame && cd mygame
uv init --package --name mygame   # or a plain virtualenv
uv add axis-mundial
```

axis-mundial needs Python 3.12 or newer. It brings FastAPI and Uvicorn with it.

## 2. Describe the world in data

Everything tunable lives in TOML files in one folder. The engine reads four of
them. Only `crafting.toml` is optional.

=== "world.toml"

    ```toml
    --8<-- "examples/quickstart/data/world.toml"
    ```

    Two scenes. `village` is **safe**: arriving there banks what you carried.
    `field` is **wild**: exploring rolls on its `explore` table, and dying there
    loses the haul. `training = true` isn't an engine field. Unknown zone keys
    are passed to your code in `zone.extra`.

=== "combat.toml"

    ```toml
    --8<-- "examples/quickstart/data/combat.toml"
    ```

    The technique catalog. Every new character knows `starting_kit`. See
    [Combat](concepts/combat.md) for what `kind`, `cast`, `recovery` and the
    rest mean.

=== "items.toml"

    ```toml
    --8<-- "examples/quickstart/data/items.toml"
    ```

=== "crafting.toml"

    ```toml
    --8<-- "examples/quickstart/data/crafting.toml"
    ```

The loader checks every id across files (an enemy's kit, loot, exits, recipe
ingredients) and refuses to start on a typo.

## 3. Write the game

```python title="game.py"
--8<-- "examples/quickstart/game.py"
```

What each part does:

1. **`Hero(Character)`**: the saved record. The engine's fields (hp, energy,
   location, inventory, haul, kit, mastery, journal) plus yours. Saves are JSON,
   so adding a field later is safe, and old saves load with its default.
2. **`stats()`**: the one required hook, your *progression provider*. Given a
   character, return max hp, max energy, power (damage scales by the power
   ratio of the two fighters) and a title shown next to their name.
3. **`new_character`, `tick`, `on_death`, `extra_state`**: optional hooks.
   Starting gear, idle catch-up, your death rule, and extra fields in the state
   the client receives. All of them are listed in
   [Games and extension points](concepts/games.md).
4. **`train` + `routes`**: game-only actions get their own routes, added
   beside the engine's with `create_app(extend=...)`.

## 4. Run it

```sh
uv run uvicorn game:app --reload
```

Open <http://127.0.0.1:8000/docs> for the interactive API, or drive it with
curl:

```sh
TOKEN=$(curl -s localhost:8000/api/register -H 'content-type: application/json' \
  -d '{"name":"Ada"}' | jq -r .token)
auth="Authorization: Bearer $TOKEN"
curl -s -X POST localhost:8000/api/train   -H "$auth" | jq '.level, .xp'
curl -s -X POST localhost:8000/api/travel  -H "$auth" -H 'content-type: application/json' -d '{"to":"field"}' | jq .location.name
curl -s -X POST localhost:8000/api/explore -H "$auth" | jq .event
```

If exploring finds a rat, a fight starts. Fights are real time, so they run
over the WebSocket: connect to `ws://localhost:8000/ws?token=$TOKEN`, then send
`{"type": "use", "action": "jab"}` to press a technique. Or turn on auto-fill
(`POST /api/auto_fill {"on": true}`) and let the engine play your side. The
[protocol reference](reference/protocol.md) lists every message.

## 5. Add a client

The engine's npm package has the wire types and the scene renderer. A client is
yours to design. Point the built SPA at the server with
`create_app(..., static_dir="client/build")` and the server serves it, with an
SPA fallback to `200.html`. See [The client package](concepts/client.md).

## Next

- [Games and extension points](concepts/games.md): every hook, and when the engine calls it.
- [Data files](reference/data-files.md): every field.
- [Requesting engine changes](project/requests.md): when your game needs something the engine lacks.
