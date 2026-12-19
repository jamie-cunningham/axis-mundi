import { describe, expect, it } from 'vitest';
import { liveLines, opacity } from './feed.ts';

const t = { showSeconds: 5, fadeSeconds: 2.5, maxLines: 3 };
const at = (s: number) => ({ at: s * 1000, id: s });

describe('floating feed', () => {
	it('drops every line once its time is up, the newest included', () => {
		const feed = [at(0), at(1), at(2)];
		expect(liveLines(feed, 2_000, t)).toHaveLength(3);
		expect(liveLines(feed, 8_000, t).map((l) => l.id)).toEqual([1, 2]);
		expect(liveLines(feed, 9_600, t)).toEqual([]);
	});
	it('caps how many float at once', () => {
		const feed = [at(0), at(0.1), at(0.2), at(0.3), at(0.4)];
		expect(liveLines(feed, 1_000, t).map((l) => l.id)).toEqual([0.2, 0.3, 0.4]);
	});
	it('fades gradually after the show time', () => {
		expect(opacity(0, 4_000, t)).toBe(1);
		expect(opacity(0, 6_250, t)).toBeCloseTo(0.5);
		expect(opacity(0, 7_500, t)).toBe(0);
	});
});
