# Client package API

```sh
npm install axis-mundial
```

Peer dependency: `svelte@^5`. The package ships TypeScript and `.svelte`
source, compiled by your Vite or SvelteKit build. Every module is also
re-exported from the package root (`import { sceneLibrary, SceneArt } from 'axis-mundial'`).

## `axis-mundial/protocol` { #protocol }

Types only. See the [protocol reference](protocol.md) for when each is sent.

| Type | Describes |
|---|---|
| `Bag` | `Record<itemId, qty>` |
| `Zone` | a zone as sent to the client (extend it for your zone extras) |
| `CoreState` | the engine's state fields (extend it with your `extra_state`) |
| `CombatMode` | `'gcd' \| 'beat'` |
| `CombatView`, `FighterView`, `CastView` | the live fight |
| `CombatEvent` | one Flow event |
| `BeatResult`, `BeatOutcome` | one Beat resolution |
| `CombatEnd` | the `combat_end` summary |
| `Batch`, `CraftMove` | a crafting batch, and `'raise' \| 'hold' \| 'lower'` |
| `ActionInfo`, `ContentView` | `GET /api/content` |
| `ChatMessage`, `Presence` | social messages |

## `axis-mundial/scene`

```ts
interface SceneDef { sky: string[]; sun?: {x, y, r, color}; ridges: Ridge[];
                     horizon?: number; ground?: string[]; props: Prop[]; hotspots: Hotspot[] }
interface Ridge   { color: string; base: number; amp: number; seed: number }
interface Prop    { type: string; x?, y?, s?, flip?, glow?, o?, /* raw shapes: */ points?, d?, w?, h?, cx?, cy?, rx?, ry?, fill?, stroke?, sw? }
interface Hotspot { label: string; icon?: string; x: number; y: number; command: string }

function sceneLibrary(data: Record<string, unknown>): { ids(): string[]; get(zone: string): SceneDef | undefined }
function ridgePath(r: Ridge, width = 100): string   // deterministic SVG path
```

## `axis-mundial/SceneArt.svelte`

| Prop | Type | |
|---|---|---|
| `scene` | `SceneDef` | what to draw |
| `id` | `string` | unique per instance (gradient ids) |
| `props` | `Snippet<[Prop[]]>` | your prop art, given the scene's props |
| `defs` | `Snippet` | extra SVG `<defs>` your props use |

Renders an `<svg viewBox="0 0 60 100">` that fills its container (`slice`).

## `axis-mundial/Sheet.svelte`

| Prop | Type | |
|---|---|---|
| `title` | `string?` | header text. Omit it for no header. |
| `onClose` | `() => void` | scrim tap or ✕ |
| `children` | `Snippet` | the panel body |

Positioned absolutely: put it inside your scene container.

## `axis-mundial/feed`

```ts
interface FeedTiming { showSeconds: number; fadeSeconds: number; maxLines: number }
function liveLines<T extends { at: number }>(feed: T[], now: number, t: FeedTiming): T[]
function opacity(at: number, now: number, t: FeedTiming): number   // 1, then easing to 0
```

`at` and `now` are milliseconds.

## `axis-mundial/idle`

```ts
class IdleWatcher {
  constructor(seconds: number, onIdle: () => void, now?: () => number)
  start(): void
  poke: () => void     // call on any input
  stop(): void
}
```

## `axis-mundial/avatar`

```ts
function hue(name: string): number      // 0..359, stable per name
function initial(name: string): string
```
