# Content as data

Every tunable number, every name and every id lives in TOML files in your
game's data folder. Code never mentions a specific action, item or zone. Change
a file, restart, and the game changes.

## Loading

```python
from axis_mundial.content import load_content
content = load_content("data")
```

[`load_content`][axis_mundial.content.load_content] reads `combat.toml`,
`items.toml`, `world.toml` and (optionally) `crafting.toml`, builds a frozen
[`Content`][axis_mundial.content.Content], then validates it. Validation checks
every cross-reference: enemy kits and loot, zone exits and explore tables,
recipe ingredients and outputs, statuses used by actions, feint disguises, the
starting kit, the auto-fill profiles, the start and respawn zones, and zone
features. All the problems are reported at once:

```text
ValueError: Bad game data:
  enemy rat: unknown action 'bite'
  zone field: unknown exit 'forest'
```

The field-by-field reference is [Data files](../reference/data-files.md).

## Adding your own data

Subclass `Content` (it's a frozen dataclass), read your own files, and pass
the extra fields and your checks in:

```python
from dataclasses import dataclass, field
from axis_mundial.content import Content, load_content as load_engine, read_toml

@dataclass(frozen=True)
class MyContent(Content):
    classes: dict = field(default_factory=dict)

def check(c: MyContent) -> list[str]:
    return [f"class {k}: no hp" for k, v in c.classes.items() if "hp" not in v]

def load_content(data_dir) -> MyContent:
    classes = read_toml("classes.toml", data_dir)
    return load_engine(data_dir, cls=MyContent, extra={"classes": classes},
                       validators=[check])
```

Your `Game` then reads `self.content.classes`. xianxia-game does exactly this
for its realms, pools and meditation tuning.

## Per-zone game keys

Any key in a `[zones.*]` table that the engine doesn't know goes into
[`Zone.extra`][axis_mundial.content.Zone]:

```toml
[zones.hall]
name = "Meditation Hall"
meditation = 1.5      # not an engine field
```

```python
mult = content.zones["hall"].extra.get("meditation", 1.0)
```

`extra` keys are also included in the zone the client receives. Validate them
in your own `validators`.

## Zone features

`features` on a zone lists what the place offers. The engine knows one: the
crafting station (`[crafting] station`). Declare any others in
`[world] features` so the validator accepts them, then check for them in your
own code.
