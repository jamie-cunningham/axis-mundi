// axis-mundial client. Import from the subpaths for tree-shaking clarity:
//   axis-mundial/protocol   wire types (View, Affordance, ChatMessage, ...)
//   axis-mundial/scene      scene data types, sceneLibrary, ridgePath
//   axis-mundial/feed       floating feed timing (liveLines, opacity)
//   axis-mundial/idle       IdleWatcher
//   axis-mundial/avatar     placeholder portrait helpers
//   axis-mundial/kits/flow, axis-mundial/kits/heatcraft   kit instance views
//   axis-mundial/SceneArt.svelte, axis-mundial/Sheet.svelte
export * from './protocol.ts';
export * from './scene.ts';
export * from './feed.ts';
export * from './idle.ts';
export * from './avatar.ts';
export { default as SceneArt } from './components/SceneArt.svelte';
export { default as Sheet } from './components/Sheet.svelte';
