import { describe, expect, it } from 'vitest';
import { ridgePath, sceneLibrary } from './scene.ts';

const scene = { sky: ['#000', '#111'], ridges: [], props: [], hotspots: [] };

describe('sceneLibrary', () => {
	it('skips comment keys', () => {
		const lib = sceneLibrary({ _note: 'hi', square: scene });
		expect(lib.ids()).toEqual(['square']);
		expect(lib.get('square')).toBe(scene);
		expect(lib.get('_note')).toBeUndefined();
	});
});

describe('ridgePath', () => {
	it('is deterministic and closed', () => {
		const r = { color: '#333', base: 40, amp: 6, seed: 3 };
		expect(ridgePath(r)).toBe(ridgePath(r));
		expect(ridgePath(r).endsWith('Z')).toBe(true);
	});
});
