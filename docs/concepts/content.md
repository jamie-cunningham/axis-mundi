# Content as data

All content and tuning live in TOML files in the game's data folder. File
names and subfolders are up to you: the loader reads every `.toml` file and
sorts tables by their top-level name.

```toml
[settings.world]          # a system's settings
start = "village"

[locations.village]       # a definition: kind "locations", id "village"
name = "Village"
exits = ["field"]
tags = { safe = true }

[text]                    # overrides for player-facing text
"explore.found" = "You gather {qty} {item}."
```

## Definitions

A system declares the kinds it reads:

```python
class RecipeDef(Definition):
    makes: Ref("items")
    needs: dict[str, int]
    station: str = "workbench"

class Cooking(System):
    definitions = {"recipes": RecipeDef}
```

Records are Pydantic models with `extra="forbid"`: an unknown field is an
error. Read them with `ctx.content.get("recipes", id)` or
`ctx.content.all("recipes")`.

A kind can be redeclared with a **subclass** to add fields. A game that wants
weapon stats on items declares `{"items": Weapon}` where `Weapon(ItemDef)`.
Two unrelated models for one kind are an error.

## References

`Ref("kind")` marks a string field that must name a definition of that kind.
It works anywhere: plain fields, lists, dict values, nested models, settings.
References are checked after every file has loaded, so order doesn't matter.

## Settings

`[settings.<system>]` is validated against the system's `settings` model and
available as `self.config`. A settings table for a system that doesn't exist
is an error.

## Texts

Every player-facing sentence the engine and kits produce has a key with an
English default (`"go.no_exit": "You can't get there from here."`). Override
any of them in `[text]`, and add your own. Wherever a key is accepted, a plain
sentence works too (`Refuse("Too sleepy.")`). Templates use `{name}` fields.

## Checks

Loading stops with **every** problem listed: unknown tables, unknown or
missing fields, wrong types, duplicate ids across files, broken references,
and anything a system's `validate(content)` returns.

See [Data files](../reference/data-files.md) for every core and kit field.
