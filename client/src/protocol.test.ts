import { describe, expect, it } from 'vitest';
import { actFor, PROTOCOL, type Affordance } from './protocol.ts';

describe('protocol', () => {
	it('turns an affordance into an act message', () => {
		const a: Affordance = {
			action: 'go',
			label: 'Gate',
			target: 'gate',
			args: {},
			group: 'travel',
			icon: '',
			enabled: true,
			reason: ''
		};
		expect(actFor(a, 3)).toEqual({ type: 'act', action: 'go', target: 'gate', args: {}, id: 3 });
		expect(PROTOCOL).toBe(2);
	});
});
