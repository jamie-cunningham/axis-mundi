// axis-mundial client. Import from the subpaths for tree-shaking clarity:
//   axis-mundial/runtime    Client: connection, store, feed, commands
//   axis-mundial/commands   matchCommand, splitName (typed text -> affordance)
//   axis-mundial/protocol   wire types (View, Affordance, ChatMessage, ...)
//   axis-mundial/scene      scene data types (layers, props, hotspots), sceneLibrary
//   axis-mundial/feed       floating feed timing (liveLines, opacity)
//   axis-mundial/idle       IdleWatcher
//   axis-mundial/avatar     placeholder portrait helpers
//   axis-mundial/kits/flow, axis-mundial/kits/heatcraft   kit view types
//   components: axis-mundial/<Name>.svelte (SceneLayers, Hotspots, Affordances,
//   Feed, Presence, CommandBar, Groups, Trade, InstanceHost, Sheet) and
//   axis-mundial/kits/FlowFight.svelte, axis-mundial/kits/Heatcraft.svelte
export * from './protocol.ts';
export * from './scene.ts';
export * from './feed.ts';
export * from './idle.ts';
export * from './avatar.ts';
export * from './commands.ts';
export { Client } from './runtime.svelte.ts';
export type { ClientOptions, FeedLine, NumberedEvent, SocketLike, StorageLike } from './runtime.svelte.ts';
export { default as SceneLayers } from './components/SceneLayers.svelte';
export { default as Hotspots } from './components/Hotspots.svelte';
export { default as Affordances } from './components/Affordances.svelte';
export { default as Feed } from './components/Feed.svelte';
export { default as Presence } from './components/Presence.svelte';
export { default as CommandBar } from './components/CommandBar.svelte';
export { default as Groups } from './components/Groups.svelte';
export { default as Trade } from './components/Trade.svelte';
export { default as InstanceHost } from './components/InstanceHost.svelte';
export { default as Sheet } from './components/Sheet.svelte';
export { default as FlowFight } from './components/kits/FlowFight.svelte';
export { default as Heatcraft } from './components/kits/Heatcraft.svelte';
