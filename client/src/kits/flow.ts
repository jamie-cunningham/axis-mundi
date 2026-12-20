// Flow kit (axis_mundial.kits.flow): the fight instance's view and events.
// The instance kind is "flow"; send commands from `InstanceView.affordances`
// ("use" with args.technique, "auto" with args.on).

import type { InstanceEvent, InstanceView } from '../protocol.ts';

export interface FlowCast {
	technique: string; // for the opponent: what it looks like (a disguise)
	name: string;
	tell: string;
	total: number; // seconds
	left: number; // seconds
	uninterruptible: boolean;
}

export interface FlowFighter {
	seat: string;
	side: string;
	name: string;
	desc: string;
	art: string;
	foe: string | null; // foe definition id, or null for an entity
	hp: number;
	max_hp: number;
	energy: number;
	max_energy: number;
	statuses: Record<string, number>; // status id -> seconds left
	cast: FlowCast | null;
	defending: string | null;
	airborne: boolean;
	// only for yourself:
	ready_in?: number;
	recovery?: number;
	cooldowns?: Record<string, number>;
	queued?: string | null;
}

export interface FlowView {
	tick: number;
	tick_seconds: number;
	range: string;
	me: FlowFighter;
	foe: FlowFighter;
	available: string[];
	locked: boolean;
	auto: boolean;
	result: 'won' | 'lost' | 'fled' | 'escaped' | null;
}

/** `view.systems.flow`: the viewer's kit outside a fight. */
export interface FlowSystemView {
	kit: string[];
	auto: boolean;
}

/** One technique in `content.systems.flow.techniques`. */
export interface FlowTechnique {
	name: string;
	desc: string;
	icon: string;
	category: string;
	kind: string;
	cost: number;
	cooldown: number;
	cast: number;
	recovery: number | null;
	damage: number;
	reach: string[] | null;
	move: string | null;
	airborne: boolean;
	uninterruptible: boolean;
	tell: string;
}

/** `content.systems.flow`. */
export interface FlowContent {
	ranges: string[];
	energy: string;
	health: string;
	techniques: Record<string, FlowTechnique>;
	statuses: Record<string, { name: string; desc: string }>;
}

/** `side` is "me", "foe" or null (range changes). */
export interface FlowEvent extends InstanceEvent {
	type:
		| 'use'
		| 'cast'
		| 'release'
		| 'fizzle'
		| 'range'
		| 'miss'
		| 'hit'
		| 'evade'
		| 'parry'
		| 'interrupted'
		| 'baited'
		| 'bait_ignored'
		| 'fled'
		| 'flee_failed';
	side: 'me' | 'foe' | null;
	technique?: string;
	damage?: number;
	status?: string;
	range?: string;
}

export function isFlow(i: InstanceView | null | undefined): i is InstanceView<FlowView> {
	return i?.kind === 'flow';
}

/** 0..1 progress of a cast bar. */
export function castProgress(c: FlowCast | null): number {
	if (!c || c.total <= 0) return 0;
	return Math.min(1, Math.max(0, 1 - c.left / c.total));
}
