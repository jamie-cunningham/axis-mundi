// The engine's wire protocol (version 2): what the server sends and accepts.
//
// Game-specific shapes (components, definitions, each system's view) are not
// here: generate them from the game's systems with
//   python -m axis_mundial.typegen mygame:SYSTEMS -o src/lib/game-types.ts
// and narrow `View<S>` with your systems' view types.
// Keep in step with axis_mundial (server) in this repo.

export const PROTOCOL = 2;

export type Bag = Record<string, number>;

export interface ResourceView {
	value: number;
	max: number;
	label: string;
}

/** The viewer's own entity. */
export interface You {
	id: string;
	name: string;
	kind: string;
	resources: Record<string, ResourceView>;
	containers: Record<string, Bag>;
	journal: string[]; // the latest lines
	journal_end: number; // total lines ever written, to spot new ones
}

/** Someone or something else in the scene. Systems add fields (`System.presence`). */
export interface PresentEntity {
	id: string;
	name: string;
	kind: string;
	[field: string]: unknown;
}

export interface Exit {
	id: string;
	name: string;
}

export interface Scene {
	id: string;
	name: string;
	desc: string;
	art: string; // art key for the client (default: the location id)
	tags: Record<string, unknown>;
	exits: Exit[];
	present: PresentEntity[];
	chat: ChatMessage[]; // recent room chat
}

/** One thing the viewer can do now: render as a button, a hotspot, or a command. */
export interface Affordance {
	action: string;
	label: string;
	target: string | null;
	args: Record<string, unknown>;
	group: string; // where to place it: "travel", "scene", "bag", ...
	icon: string;
	enabled: boolean;
	reason: string; // why it is disabled, for the player
}

/** The instance the viewer is in (a fight, a crafting batch...). `V` is the
 * instance type's own view; `kind` says which (`"flow"`, `"heatcraft"`...). */
export interface InstanceView<V = unknown> {
	id: string;
	kind: string;
	view: V;
	affordances: Affordance[]; // commands: send them like any affordance
	outcome: string | null;
}

/** Sent to members after every change inside an instance (many per second
 * for a fight). The last one has `closed: true`; a fresh view follows. */
export interface InstanceMessage<V = unknown, E = InstanceEvent>
	extends InstanceView<V> {
	type: 'instance';
	at: number;
	events: E[];
	closed: boolean;
}

export interface InstanceEvent {
	type: string;
	tick: number;
	[field: string]: unknown;
}

/** Everything one viewer's client shows. `S` maps system names to their views. */
export interface View<S extends Record<string, unknown> = Record<string, unknown>> {
	protocol: number;
	you: You;
	scene: Scene;
	affordances: Affordance[]; // world actions (only chat while in an instance)
	instance: InstanceView | null;
	systems: Partial<S>;
}

export interface ChatMessage {
	type: 'message';
	id: number;
	at: number; // seconds since the epoch (server clock)
	kind: 'chat' | 'whisper' | 'ambient' | 'notice' | string;
	name?: string;
	text: string;
	location?: string;
	to?: string; // whispers: the listener's name
	group?: string; // group chat: the group's id
	group_name?: string;
}

// ----- core systems' parts of the view (view.systems.<name>) -----------------

export interface GroupMember {
	id: string;
	name: string;
	role: string;
	online: boolean;
}

export interface GroupInfo {
	id: string;
	type: string;
	label: string; // the type's display name ("Party")
	name: string;
	role: string; // your role
	roles: string[]; // highest first
	can: { invite: boolean; kick: boolean; promote: boolean };
	chat: boolean;
	members: GroupMember[];
}

export interface GroupInvite {
	group: string;
	name: string;
	type: string;
	label: string;
	by: string;
}

/** `view.systems.groups`. */
export interface GroupsView {
	groups: GroupInfo[];
	invites: GroupInvite[];
}

export interface TradeSide {
	id: string;
	name: string;
	items: Record<string, number>;
	ok: boolean;
}

/** `view.systems.trade` while trading. */
export interface TradeView {
	id: string;
	you: TradeSide;
	them: TradeSide;
}

/** `view.systems.shop` where the shop kit has a shop. */
export interface ShopView {
	id: string;
	name: string;
	currency: string;
	sells: Record<string, { price: number; stock: number | null }>;
	buys: Record<string, number>;
}

/** `GET /api/content`: static labels. */
export interface ContentView<S extends Record<string, unknown> = Record<string, unknown>> {
	protocol: number;
	items: Record<string, { name: string; desc: string }>;
	resources: Record<string, { label: string }>;
	actions: Record<string, { label: string; group: string; icon: string; verbs: string[] }>;
	systems: Partial<S>;
}

export interface Health {
	ok: boolean;
	version: string;
	protocol: number;
}

/** `POST /api/register`. */
export interface Registered<S extends Record<string, unknown> = Record<string, unknown>> {
	token: string;
	id: string;
	view: View<S>;
}

/** `POST /api/act` (refusals are HTTP 400 `{detail}`). */
export interface ActResult<S extends Record<string, unknown> = Record<string, unknown>> {
	ok: boolean;
	error?: string;
	reply: Record<string, unknown>;
	view: View<S>;
}

export type ClientMessage =
	| { type: 'act'; action: string; target?: string | null; args?: Record<string, unknown>; id?: number | string }
	| { type: 'text'; text: string; id?: number | string }
	| { type: 'ping' };

export type ServerMessage<S extends Record<string, unknown> = Record<string, unknown>> =
	| { type: 'view'; view: View<S> }
	| ChatMessage
	| InstanceMessage
	| {
			type: 'result';
			id: number | string | null;
			ok: boolean;
			error?: string;
			reply: Record<string, unknown>;
	  }
	| { type: 'pong' };

/** The act message for an affordance (what a button press sends). */
export function actFor(a: Affordance, id?: number | string): ClientMessage {
	return { type: 'act', action: a.action, target: a.target, args: a.args, id };
}
