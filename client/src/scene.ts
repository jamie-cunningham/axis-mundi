// Data-driven portrait scenes: types, a scene library, and drawing helpers.
// A game keeps its scenes in a JSON file (keys starting with "_" are notes)
// and its own prop art in a component it passes to <SceneArt>.

export interface Ridge {
	color: string;
	base: number;
	amp: number;
	seed: number;
}

/** A named piece (pine, gate, ...) or a raw shape (poly, rect, ellipse, path). */
export interface Prop {
	type: string;
	x?: number;
	y?: number;
	s?: number;
	flip?: boolean;
	glow?: boolean;
	o?: number;
	// raw shapes
	points?: string;
	d?: string;
	w?: number;
	h?: number;
	cx?: number;
	cy?: number;
	rx?: number;
	ry?: number;
	fill?: string;
	stroke?: string;
	sw?: number;
}

export interface Hotspot {
	label: string;
	icon?: string;
	x: number;
	y: number;
	command: string;
}

export interface SceneDef {
	sky: string[];
	sun?: { x: number; y: number; r: number; color: string };
	ridges: Ridge[];
	horizon?: number;
	ground?: string[];
	props: Prop[];
	hotspots: Hotspot[];
}

export interface SceneLibrary {
	ids(): string[];
	get(zone: string): SceneDef | undefined;
}

/** Wrap a game's scenes.json. Keys starting with "_" are comments. */
export function sceneLibrary(data: Record<string, unknown>): SceneLibrary {
	const all = Object.fromEntries(
		Object.entries(data).filter(([k]) => !k.startsWith('_'))
	) as Record<string, SceneDef>;
	return {
		ids: () => Object.keys(all),
		get: (zone) => all[zone]
	};
}

/** Deterministic wavy ridge line, so each scene always looks the same. */
export function ridgePath(r: Ridge, width = 100) {
	let seed = r.seed;
	const rand = () => {
		seed = (seed * 9301 + 49297) % 233280;
		return seed / 233280;
	};
	let d = `M0,60 L0,${r.base}`;
	for (let x = 0; x <= width; x += 5) {
		const y = r.base - Math.sin(x / 9 + r.seed) * r.amp * 0.6 - rand() * r.amp;
		d += ` L${x},${y.toFixed(1)}`;
	}
	return d + ` L${width},60 Z`;
}
