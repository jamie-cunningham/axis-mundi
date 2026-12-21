import { describe, expect, it } from 'vitest';
import { render } from 'svelte/server';
import { sceneLibrary } from './scene.ts';
import SceneLayers from './components/SceneLayers.svelte';
import Stripe from './components/Stripe.test.svelte';

const scene = {
	layers: [
		{ type: 'gradient', from: '#000', to: '#111' },
		{ type: 'disc', x: 30, y: 20, r: 4, color: '#fff' },
		{ type: 'stripe', y: 50 },
		{ type: 'unknown' }
	],
	props: [],
	hotspots: []
};

describe('sceneLibrary', () => {
	it('skips comment keys', () => {
		const lib = sceneLibrary({ _note: 'hi', square: scene });
		expect(lib.ids()).toEqual(['square']);
		expect(lib.get('square')).toBe(scene);
		expect(lib.get('_note')).toBeUndefined();
	});
});

describe('SceneLayers', () => {
	it('draws built-in and registered layers, and skips unknown ones', () => {
		const { body } = render(SceneLayers, { props: { scene, id: 'sq', layers: { stripe: Stripe } } });
		expect(body).toContain('linearGradient');
		expect(body).toContain('<circle');
		expect(body).toContain('class="stripe"');
	});
});
