# The client package

```sh
npm install axis-mundial
```

The client package is deliberately small: the wire types, plus presentation
pieces that know nothing about any genre. Each game writes its own client
(state store, screens, art) on top. It ships TypeScript and Svelte 5 source,
compiled by your Vite/SvelteKit build.

| Import | What |
|---|---|
| `axis-mundial/protocol` | types for every request and message: `CoreState`, `CombatView`, `CombatEvent`, `ChatMessage`, `Presence`, `ContentView`, ... |
| `axis-mundial/scene` | scene data types, `sceneLibrary(json)`, `ridgePath` |
| `axis-mundial/SceneArt.svelte` | draws a portrait scene: sky, sun, parallax ridges, ground, then your props |
| `axis-mundial/Sheet.svelte` | a bottom sheet for panels |
| `axis-mundial/feed` | `liveLines` / `opacity`: lines that float over the scene and fade |
| `axis-mundial/idle` | `IdleWatcher`: call back once after a quiet period |
| `axis-mundial/avatar` | stable placeholder colour and initial per name |

## Extending the protocol types

Your server adds fields with `extra_state` and friends. Mirror them on the
client by extending the engine's types:

```ts
import type { CoreState, Zone } from 'axis-mundial/protocol';

export interface MyZone extends Zone { training?: boolean }
export interface MyState extends CoreState {
  location: MyZone;
  level: number;
  xp: number;
}
```

## Scenes as data

Scenes live in a JSON file in your client (keys starting with `_` are
comments), one per zone id. Each has a sky gradient, optional sun, ridge
layers, a horizon and ground, `props`, and `hotspots` (tappable labels that run
a command):

```ts
import scenes from './data/scenes.json';
import { sceneLibrary } from 'axis-mundial/scene';
export const { get: sceneFor, ids: sceneIds } = sceneLibrary(scenes);
```

`<SceneArt>` draws the landscape. You supply the prop art, either your own
placeholder library or real illustrations, as a snippet:

```svelte
<script lang="ts">
  import SceneArt from 'axis-mundial/SceneArt.svelte';
  import Props from './Props.svelte';
  let { scene, id } = $props();
</script>

<SceneArt {scene} {id}>
  {#snippet props(list)}<Props props={list} />{/snippet}
  {#snippet defs()}<radialGradient id="glow">...</radialGradient>{/snippet}
</SceneArt>
```

The scene's viewBox is 60×100 (portrait). Ridges are drawn in 100×60 and
squeezed above the horizon.

Full API: [Client package API](../reference/client.md).
