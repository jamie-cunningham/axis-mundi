"""Genre-neutral engine for scene-based multiplayer RPGs.

Public surface (semver applies to these):
    axis_mundial.content    Content, load_content, Action, Zone, ... data loading
    axis_mundial.character  Character (subclass it)
    axis_mundial.game       Game (subclass it), Stats, GameError
    axis_mundial.store      Store
    axis_mundial.app        create_app, Deps
    axis_mundial.hub        Hub (room chat, whispers, presence)
    axis_mundial.crafting   heat-band crafting minigame
    axis_mundial.combat     engine (beat), realtime (gcd), sessions, ai
"""

__version__ = "0.1.0"
