// Data-driven scenes: types and a scene library. A game keeps its scenes in a
// JSON file (keys starting with "_" are notes). <SceneLayers> draws a scene's
// layers back to front (built-in "gradient" and "disc", plus layer types the
// game registers), then the game's props; <Hotspots> places its tappable spots.

/** One layer of a scene. `type` picks the drawing: a built-in or a game's. */
export interface Layer {
	type: string;
	[field: string]: unknown;
}

/** Built-in: a vertical gradient band from `y` down `h` units (default: all). */
export interface GradientLayer extends Layer {
	type: 'gradient';
	from: string;
	to: string;
	y?: number;
	h?: number;
	o?: number;
}

/** Built-in: a filled circle (a sun, a moon, a glow). */
export interface DiscLayer extends Layer {
	type: 'disc';
	x: number;
	y: number;
	r: number;
	color: string;
	o?: number;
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

/** A tappable spot, x/y in % of the art box. With `action` (and `target`) it
 * shows while you have that affordance; with `command` it runs typed text. */
export interface Hotspot {
	label: string;
	icon?: string;
	x: number;
	y: number;
	action?: string;
	target?: string | null;
	command?: string;
}

export interface SceneDef {
	width?: number; // viewBox width, default 60 (portrait)
	height?: number; // viewBox height, default 100
	layers: Layer[];
	props: Prop[];
	hotspots: Hotspot[];
	[field: string]: unknown; // a game's own scene keys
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
