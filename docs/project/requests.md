# Requesting engine changes

axis-mundial has one owner: the
[xianxia-game](https://github.com/jamie-cunningham/xianxia-game) project. Other
games (and the agents working on them) read the engine and use releases, but
never push to it and never patch an installed copy.

When your game needs something the engine lacks:

1. Check what kind of thing it is. A rule that only your game has is a
   [system](../concepts/systems.md) in your game. Missing *machinery* (a noun,
   verb, effect, event or hook core lacks) is a core request. A rule system
   two games would share can be a kit request.
2. [Open an issue](https://github.com/jamie-cunningham/axis-mundial/issues/new)
   with: what you need, why (the game feature it unblocks), and the smallest
   API that would do it, ideally as a code sketch of how your game would call it.
3. The owner builds it, releases a version, and replies on the issue with the
   version number. Bump your pins.

Until then, work around it in your game, and say in the issue what the
workaround is so it can be removed later.
