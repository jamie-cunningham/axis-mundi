# Client package API

```sh
npm install axis-mundial
```

Peer dependency: `svelte@^5`. The package ships TypeScript and `.svelte`
source, compiled by your Vite or SvelteKit build. Every module is also
re-exported from the package root (`import { sceneLibrary, SceneArt } from 'axis-mundial'`).

## `axis-mundial/protocol` { #protocol }

Wire types for protocol version 2. See the [protocol reference](protocol.md)
for when each is sent. A game's own shapes come from
[`axis_mundial.typegen`](../concepts/client.md#generated-types).

| Export | Describes |
|---|---|
| `PROTOCOL` | `2` |
| `View<S>` | one viewer's view; `S` maps system names to their view types |
| `You`, `ResourceView`, `Bag` | the viewer's own entity |
| `Scene`, `Exit`, `PresentEntity` | the location and who is there |
| `Affordance` | one thing the viewer can do |
| `ChatMessage` | chat, whisper, ambient and notice lines |
| `InstanceView<V>`, `InstanceMessage<V, E>`, `InstanceEvent` | the viewer's instance and its updates |
| `ContentView<S>`, `Health`, `Registered<S>`, `ActResult<S>` | REST responses |
| `ClientMessage`, `ServerMessage<S>` | WebSocket messages |
| `actFor(affordance, id?)` | the `act` message for a button press |

## `axis-mundial/kits/flow`

Types for the Flow kit's fight instance (`kind: "flow"`): `FlowView`,
`FlowFighter`, `FlowCast`, `FlowEvent`; `isFlow(instance)` narrows an
`InstanceView`, and `castProgress(cast)` gives a cast bar's 0..1 fill.

## `axis-mundial/kits/heatcraft`

Types for the heatcraft batch (`kind: "heatcraft"`): `HeatcraftView`,
`HeatTurn`, `HeatMove`; `isHeatcraft(instance)`, and
`preview(view, raiseBy, lowerBy)` gives where the heat lands for each move.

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
