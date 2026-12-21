"""axis-mundial: the machinery for persistent, scene-based, multiplayer RPGs.

Core knows the genre's nouns and verbs, never a game's rules. A game is a
list of systems (its own plus optional kits) handed to `World`.

Public surface (semver applies to these modules):
    axis_mundial.world      World, UnitOfWork, Result, Commit, PROTOCOL
    axis_mundial.system     System, action, on, guard, catch_up, every,
                            Requires, Affordance, ResourceSpec, Refuse, NotHere
    axis_mundial.schema     Component, Definition, Settings, Ref
    axis_mundial.entity     Entity, Location
    axis_mundial.effects    Effect and the built-in effects
    axis_mundial.events     Event
    axis_mundial.context    Context
    axis_mundial.instance   Instance, Controller, Member, OpenInstance
    axis_mundial.content    Content, load_content
    axis_mundial.core       LocationDef, ItemDef, WorldSettings, Cooldowns
    axis_mundial.groups     GroupTypeDef, Group and the group effects
    axis_mundial.trade      Trade (two-player swaps)
    axis_mundial.npc        Mind, NpcDef, npc_id
    axis_mundial.ledger     LedgerDef, Draw, Release, Shift
    axis_mundial.triggers   TriggerDef, Marks, SetMark
    axis_mundial.store      Store, SqliteStore
    axis_mundial.app        create_app
    axis_mundial.typegen    generate (and `python -m axis_mundial.typegen`)
    axis_mundial.testing    FakeClock, make_world, run_for, Player
    axis_mundial.migrate    migrate_legacy, legacy_records
    axis_mundial.kits.*     explore, loot, haul, flow, heatcraft, shop
"""

__version__ = "0.5.0"
