import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { IdleWatcher } from './idle.ts';

describe('IdleWatcher', () => {
	beforeEach(() => vi.useFakeTimers());
	afterEach(() => vi.useRealTimers());

	it('fires once after the quiet period', () => {
		const fn = vi.fn();
		const w = new IdleWatcher(10, fn);
		w.start();
		vi.advanceTimersByTime(9_000);
		expect(fn).not.toHaveBeenCalled();
		vi.advanceTimersByTime(1_000);
		expect(fn).toHaveBeenCalledTimes(1);
		vi.advanceTimersByTime(60_000);
		expect(fn).toHaveBeenCalledTimes(1);
	});

	it('any input resets the clock', () => {
		const fn = vi.fn();
		const w = new IdleWatcher(10, fn);
		w.start();
		vi.advanceTimersByTime(8_000);
		w.poke();
		vi.advanceTimersByTime(8_000);
		expect(fn).not.toHaveBeenCalled();
		vi.advanceTimersByTime(2_000);
		expect(fn).toHaveBeenCalledTimes(1);
		w.stop();
	});
});
