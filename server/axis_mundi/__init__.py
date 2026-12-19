"""Genre-neutral engine for scene-based multiplayer RPGs.

Public surface (semver applies to these):
    axis_mundi.content    Content, load_content, Action, Zone, ... data loading
    axis_mundi.character  Character (subclass it)
    axis_mundi.game       Game (subclass it), Stats, GameError
    axis_mundi.store      Store
    axis_mundi.app        create_app, Deps
    axis_mundi.hub        Hub (room chat, whispers, presence)
    axis_mundi.crafting   heat-band crafting minigame
    axis_mundi.combat     engine (beat), realtime (gcd), sessions, ai
"""

__version__ = "0.1.0"
