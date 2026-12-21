# Client package API

```sh
npm install axis-mundial
```

Peer dependency: `svelte@^5.16`. The package ships TypeScript and `.svelte`
source, compiled by your Vite or SvelteKit build. Every module is also
re-exported from the package root (`import { Client, SceneLayers } from 'axis-mundial'`).

## `axis-mundial/runtime` { #runtime }

```ts
new Client<S>(options?: {
  base?: string;            // server origin; default: this page
  tokenKey?: string;        // localStorage key for the login token
  storage?: StorageLike | null;
  fetch?: typeof fetch;
  socket?: (url: string) => SocketLike;
  backfill?: number;        // journal lines shown when a saved character loads (6)
  feedLimit?: number;       // 200
  eventLimit?: number;      // instance events kept (60)
  maxRetryMs?: number;      // reconnect backoff cap (10000)
})
```

| Member | |
|---|---|
| `token`, `content`, `view`, `connected`, `busy` | reactive state |
| `you`, `scene`, `present`, `affordances`, `instance` | parts of the view; `affordances` puts the instance's commands first |
| `events: NumberedEvent[]` | the current instance's events, each with a `seq` |
| `closed: InstanceMessage \| null` | the last instance's closing message, until `dismiss()` |
| `feed: FeedLine[]` | `{id, kind, text, who?, to?, group?, at}`; kinds: chat kinds (incl. `group`), `journal`, `error`, your own |
| `groups: GroupsView`, `trade: TradeView \| null` | the core groups and trade parts of the view |
| `boot()`, `register(name)`, `logout()` | session |
| `act(action, target?, args?)` | REST; adopts the returned view; refusals go to the feed |
| `send(action, target?, args?)` | over the socket without waiting (REST while disconnected) |
| `press(affordance, {fast?})` | a disabled one shows its reason instead |
| `run(text)` | an affordance the text names, else the server's parser |
| `say(text)`, `whisper(to, text)`, `groupSay(text, group?)`, `offer(items)`, `refresh()` | chat, group chat, set your trade offer |
| `system(name)`, `find(action, target?)`, `itemName(id)`, `actionLabel(id)` | lookups |
| `on(type, fn)` | `view`, `message`, `instance`, `closed`, `error`; returns an unsubscribe |
| `push(kind, text, who?, to?, group?)` | add a feed line |
| `receive(msg)`, `adopt(view, backfill?)` | feed server messages in yourself (tests, other transports) |

## `axis-mundial/commands`

```ts
function matchCommand(text: string, affordances: Affordance[], content: {actions} | null): Affordance | null
function splitName(rest: string, names: string[]): { name: string; text: string } | null
```

## Components { #components }

| Import | Props |
|---|---|
| `axis-mundial/SceneLayers.svelte` | `scene: SceneDef`, `id` (unique: gradient ids), `layers?: Record<type, Component<LayerProps>>`, `props?: Snippet<[Prop[]]>`, `defs?: Snippet`, `fit?` (`preserveAspectRatio`, default `xMidYMid slice`) |
| `axis-mundial/Hotspots.svelte` | `client`, `hotspots: Hotspot[]`, `spot?: Snippet<[Hotspot, press, Affordance \| null]>`; place inside a positioned art box |
| `axis-mundial/Affordances.svelte` | `client`, `items?`, `group?`, `fast?`, `button?: Snippet<[Affordance, press]>` |
| `axis-mundial/Feed.svelte` | `lines: FeedLine[]`, `timing?`, `compact?`, `compactLines?`, `line?: Snippet<[FeedLine]>`, `toggle?: Snippet<[expanded, unseen]>` |
| `axis-mundial/Presence.svelte` | `people: PresentEntity[]`, `mode?: 'float' \| 'list'`, `max?`, `onpick?`, `badge?: Snippet<[PresentEntity]>`, `subtitle?`, `empty?` |
| `axis-mundial/CommandBar.svelte` | `client`, `value` (bindable), `placeholder?`, `id?`, `intercept?: (text) => boolean \| Promise<boolean>` |
| `axis-mundial/Groups.svelte` | `client`, `member?: Snippet<[GroupMember, GroupInfo]>`, `empty?`; your groups, members, invites and the server's form / join / decline / leave buttons |
| `axis-mundial/Trade.svelte` | `client`, `container?` (default `bag`), `filter?: (item) => boolean`, `title?: Snippet<[name]>`; renders nothing outside a trade |
| `axis-mundial/InstanceHost.svelte` | `client`, `views?: Record<kind, Component<{client}>>`, `fallback?: Snippet` |
| `axis-mundial/kits/FlowFight.svelte` | `client`, `onclose?` |
| `axis-mundial/kits/Heatcraft.svelte` | `client`, `ingredients?: (item) => boolean`, `title?: Snippet`, `gauge?: Snippet<[HeatcraftView]>` |

A layer component gets `LayerProps` `{layer, id, index, width, height}` and
draws SVG: start it with `<svelte:options namespace="svg" />`.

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
| `ChatMessage` | chat, whisper, ambient, notice and group lines |
| `GroupsView`, `GroupInfo`, `GroupMember`, `GroupInvite` | `view.systems.groups` |
| `TradeView`, `TradeSide` | `view.systems.trade` |
| `ShopView` | `view.systems.shop` (shop kit) |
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
interface SceneDef { width?: number; height?: number;   // viewBox, default 60 x 100 (portrait)
                     layers: Layer[]; props: Prop[]; hotspots: Hotspot[]; [key: string]: unknown }
interface Layer         { type: string; [field: string]: unknown }
interface GradientLayer { type: 'gradient'; from: string; to: string; y?: number; h?: number; o?: number }
interface DiscLayer     { type: 'disc'; x: number; y: number; r: number; color: string; o?: number }
interface Prop    { type: string; x?, y?, s?, flip?, glow?, o?, /* raw shapes: */ points?, d?, w?, h?, cx?, cy?, rx?, ry?, fill?, stroke?, sw? }
interface Hotspot { label: string; icon?: string; x: number; y: number;
                    action?: string; target?: string | null;   // shown while you have this affordance
                    command?: string }                         // or: run as typed text

function sceneLibrary(data: Record<string, unknown>): { ids(): string[]; get(zone: string): SceneDef | undefined }
```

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
