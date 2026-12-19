// The engine's wire protocol: what the server sends and accepts.
//
// A game extends these with its own fields (e.g. `interface MyState extends
// CoreState { ... }`). Keep in step with axis_mundial (server) in this repo.

export type Bag = Record<string, number>;

export interface Zone {
	id: string;
	name: string;
	risk: 'safe' | 'wild';
	desc: string;
	band: string;
	features: string[];
	exits: { id: string; name: string }[];
}

export type CombatMode = 'gcd' | 'beat';

export interface CastView {
	action: string;
	name: string;
	tell: string;
	total: number; // seconds
	left: number; // seconds, as of the last tick
	uninterruptible: boolean;
}

export interface FighterView {
	name: string;
	hp: number;
	max_hp: number;
	energy: number;
	max_energy: number;
	statuses: Record<string, number>;
	desc?: string;
	id?: string;
	// beat mode
	tell?: { action: string; name: string; text: string; releases_in: number } | null;
	// gcd mode (timers in seconds as of the last tick)
	cast?: CastView | null;
	defending?: string | null;
	airborne?: boolean;
	ready_in?: number;
	recovery?: number;
	cooldowns?: Record<string, number>;
	queued?: string | null;
}

export interface CombatView {
	mode: CombatMode;
	id: string;
	range: 'near' | 'far';
	me: FighterView;
	foe: FighterView;
	available: string[];
	locked: boolean;
	auto_fill: boolean;
	// beat mode
	beat?: number;
	window?: number;
	deadline_in?: number;
	foe_posture?: string | null;
	selection?: string | null;
	committed?: boolean;
	// gcd mode
	tick?: number;
	tick_seconds?: number;
}

/** One thing that happened on a gcd tick, from the player's point of view. */
export interface CombatEvent {
	id: number;
	t: number;
	side: 'me' | 'foe' | null;
	type:
		| 'use'
		| 'cast'
		| 'release'
		| 'hit'
		| 'miss'
		| 'evade'
		| 'parry'
		| 'interrupted'
		| 'baited'
		| 'feint'
		| 'fizzle'
		| 'range'
		| 'fled'
		| 'flee_failed';
	action?: string;
	damage?: number;
	status?: string;
	range?: string;
	from?: string;
}

export interface BeatOutcome {
	action: string;
	damage_dealt: number;
	damage_taken: number;
	interrupted: boolean;
	fled: boolean;
	notes: string[];
	category: string;
	airborne: boolean;
	whiffed: boolean;
}

export interface BeatResult {
	beat: number;
	me: BeatOutcome;
	foe: BeatOutcome;
	early: boolean;
}

export interface Batch {
	heat: number;
	band: [number, number];
	step: number;
	steps: number;
	good: number;
	drift: number;
	history: { move: string; drift: number; heat: number; ok: boolean }[];
	done: boolean;
}

/** What `GET /api/state` (and every REST action) returns, before game fields. */
export interface CoreState {
	id: string;
	name: string;
	title: string;
	hp: number;
	max_hp: number;
	energy: number;
	max_energy: number;
	power: number;
	location: Zone;
	inventory: Bag;
	haul: Bag;
	kit: string[];
	mastery: Bag;
	auto_fill: boolean;
	combat_mode: CombatMode;
	log: string[];
	log_end: number;
	combat: CombatView | null;
	crafting: Batch | null;
}

export type CraftMove = 'raise' | 'hold' | 'lower';

/** Sent once a fight ends. Games may add fields (e.g. progress lost). */
export interface CombatEnd {
	outcome: 'victory' | 'defeat' | 'fled';
	enemy: string;
	loot: Bag;
	lost?: Bag;
}

export interface ActionInfo {
	id: string;
	name: string;
	desc: string;
	posture: string;
	kind: string;
	cost: number; // combat energy (each game names it)
	windup: number;
	cast: number;
	recovery: number | null;
	cooldown: number;
	active: number;
	damage: number;
	uninterruptible: boolean;
	category: 'offense' | 'defense' | 'movement' | 'utility';
	reach: string[];
	move: string | null;
}

export interface ContentView {
	energy_name: string;
	actions: Record<string, ActionInfo>;
	statuses: Record<string, { name: string; desc: string }>;
	items: Record<string, { name: string; desc: string; usable: boolean }>;
	recipes: Record<string, { ingredients: Bag; output: string; steps: number; band: number[] }>;
	crafting: { station: string; raise: number; lower: number; drift: number[]; start_heat: number };
}

export interface ChatMessage {
	id: number;
	kind: 'chat' | 'system' | 'whisper' | 'ambient' | 'notice';
	name: string;
	text: string;
	zone: string;
	to?: string;
	at: number;
}

export interface Presence {
	id: string;
	name: string;
	zone: string;
	where: string;
	title: string;
	fighting: boolean;
}

