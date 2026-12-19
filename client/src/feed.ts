// Which feed lines float over the scene right now. Every line, the newest
// included, shows briefly, fades out gradually, then leaves the scene; the
// full history stays one tap away.

export interface FeedTiming {
	showSeconds: number;
	fadeSeconds: number;
	maxLines: number;
}

export function liveLines<T extends { at: number }>(feed: T[], now: number, t: FeedTiming): T[] {
	const life = (t.showSeconds + t.fadeSeconds) * 1000;
	return feed.filter((l) => now - l.at < life).slice(-t.maxLines);
}

/** Opacity of a line at `now`: 1 while showing, easing to 0 across the fade. */
export function opacity(at: number, now: number, t: FeedTiming): number {
	const age = (now - at) / 1000;
	if (age <= t.showSeconds) return 1;
	const f = (age - t.showSeconds) / Math.max(0.001, t.fadeSeconds);
	return Math.max(0, 1 - f);
}
