// Heatcraft kit (axis_mundial.kits.heatcraft): the batch instance's view.
// Start a batch with the "craft" action (args.ingredients); tend it with the
// instance's "tend" affordances (args.move = "raise" | "hold" | "lower").

import type { Bag, InstanceView } from '../protocol.ts';

export type HeatMove = 'raise' | 'hold' | 'lower';

export interface HeatTurn {
	move: HeatMove;
	drift: number;
	heat: number;
	ok: boolean;
}

export interface HeatcraftView {
	recipe: string | null; // null: an unknown mixture (it will fail)
	heat: number; // 0..100
	band: [number, number];
	step: number;
	steps: number;
	good: number;
	drift: number; // the drift the next turn applies
	history: HeatTurn[];
}

/** `content.systems.heatcraft`. Recipes hide their band and steps. */
export interface HeatcraftContent {
	station: string;
	raise: number;
	lower: number;
	drift: [number, number];
	start_heat: number;
	recipes: Record<string, { ingredients: Bag; output: string; station: unknown }>;
}

export function isHeatcraft(i: InstanceView | null | undefined): i is InstanceView<HeatcraftView> {
	return i?.kind === 'heatcraft';
}

/** Where heat would land for each move this turn. */
export function preview(v: HeatcraftView, raiseBy: number, lowerBy: number): Record<HeatMove, number> {
	const clamp = (n: number) => Math.max(0, Math.min(100, n));
	return {
		raise: clamp(v.heat + v.drift + raiseBy),
		hold: clamp(v.heat + v.drift),
		lower: clamp(v.heat + v.drift - lowerBy)
	};
}
