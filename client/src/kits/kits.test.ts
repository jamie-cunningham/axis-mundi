import { describe, expect, it } from 'vitest';
import { castProgress, isFlow } from './flow.ts';
import { isHeatcraft, preview, type HeatcraftView } from './heatcraft.ts';

describe('kits', () => {
	it('flow helpers', () => {
		expect(castProgress(null)).toBe(0);
		const c = { technique: 'x', name: 'X', tell: '', total: 2, left: 0.5, uninterruptible: false };
		expect(castProgress(c)).toBe(0.75);
		expect(isFlow({ id: 'f', kind: 'flow', view: {}, affordances: [], outcome: null })).toBe(true);
		expect(isFlow(null)).toBe(false);
	});
	it('heatcraft preview clamps', () => {
		const v: HeatcraftView = {
			recipe: 'a', heat: 95, band: [40, 60], step: 0, steps: 3, good: 0, drift: 4, history: []
		};
		expect(preview(v, 14, 14)).toEqual({ raise: 100, hold: 99, lower: 85 });
		expect(isHeatcraft({ id: 'h', kind: 'heatcraft', view: {}, affordances: [], outcome: null })).toBe(true);
	});
});
