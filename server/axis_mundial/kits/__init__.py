"""Kits: optional, reusable rule systems built only on the public core API.

A kit is an ordinary `System`. Core never imports kits; a game lists the ones
it wants next to its own systems:

    from axis_mundial.kits.explore import Explore
    from axis_mundial.kits.haul import Haul

    world = World([Explore(), Haul(), MyGameSystem()], DATA)

Kits in this release:

    explore   weighted explore tables per location (gather, events, text)
    loot      loot tables and a `Loot` effect that rolls them
    haul      carried items banked in safe places, lost on a configurable event
    flow      real-time combat with a global cooldown, as an instance
    heatcraft the heat-band crafting minigame, as an instance
    shop      NPC shops that buy and sell for a currency item
"""
