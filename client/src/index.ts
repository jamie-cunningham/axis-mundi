// axis-mundi client. Import from the subpaths for tree-shaking clarity:
//   axis-mundi/protocol   wire types (CoreState, CombatView, ChatMessage, ...)
//   axis-mundi/scene      scene data types, sceneLibrary, ridgePath
//   axis-mundi/feed       floating feed timing (liveLines, opacity)
//   axis-mundi/idle       IdleWatcher
//   axis-mundi/avatar     placeholder portrait helpers
//   axis-mundi/SceneArt.svelte, axis-mundi/Sheet.svelte
export * from './protocol.ts';
export * from './scene.ts';
export * from './feed.ts';
export * from './idle.ts';
export * from './avatar.ts';
export { default as SceneArt } from './components/SceneArt.svelte';
export { default as Sheet } from './components/Sheet.svelte';
