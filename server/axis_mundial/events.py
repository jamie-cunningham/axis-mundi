"""Events: what happened, for other systems to react to.

Core emits these (games add their own with the `Emit` effect):

| name | actor | data |
|---|---|---|
| `entity.created` | new player | `{}` |
| `entity.spawned` / `entity.despawned` | the entity | `{}` |
| `entity.connected` / `entity.disconnected` | player | `{}` (first / last connection) |
| `entity.moved` | entity | `{"from", "to"}` |
| `action.started` | actor | `{"action", "target"}` (before the resolver runs) |
| `action.done` | actor | `{"action", "target"}` |
| `component.changed` | entity | `{"component"}` |
| `resource.changed` | entity | `{"resource", "change"}` |
| `items.changed` | entity | `{"container", "item", "qty"}` |
| `location.changed` | None | `{"component"}` |
| `instance.opened` | each member | `{"instance", "type", "sides"}` |
| `instance.closed` | each member | `{"instance", "type", "outcome"}` |
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Event:
    """One thing that happened. `actor` is the entity it is about, if any."""

    name: str
    actor: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
    location: str | None = None
