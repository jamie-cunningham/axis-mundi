// Idle detection: after a stretch with no input, call back once. A game
// decides what idling means (e.g. settle into an idle activity) and when it's OK.

export class IdleWatcher {
	private timer: ReturnType<typeof setTimeout> | null = null;
	private last = 0;

	constructor(
		private seconds: number,
		private onIdle: () => void,
		private now: () => number = () => Date.now()
	) {}

	/** Call on any player input. */
	poke = () => {
		this.last = this.now();
		this.arm();
	};

	start() {
		this.poke();
	}

	stop() {
		if (this.timer) clearTimeout(this.timer);
		this.timer = null;
	}

	private arm() {
		if (this.timer) clearTimeout(this.timer);
		this.timer = setTimeout(() => {
			this.timer = null;
			if (this.now() - this.last >= this.seconds * 1000 - 5) this.onIdle();
		}, this.seconds * 1000);
	}
}
