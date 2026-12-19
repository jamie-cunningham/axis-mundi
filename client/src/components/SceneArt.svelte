<script lang="ts">
	// Draws one portrait scene (60x100 viewBox) from scene data: sky, sun,
	// parallax ridges, ground, then the game's props. The game supplies the prop
	// art as a snippet (its own placeholder library or real art), plus any extra
	// SVG <defs> (gradients its props use).
	import type { Snippet } from 'svelte';
	import { ridgePath, type Prop, type SceneDef } from '../scene.ts';

	let {
		scene,
		id,
		props,
		defs
	}: { scene: SceneDef; id: string; props?: Snippet<[Prop[]]>; defs?: Snippet } = $props();
	const horizon = $derived(scene.horizon ?? 46);
	const ground = $derived(scene.ground ?? ['#6b5a48', '#3a2e24']);
</script>

<svg viewBox="0 0 60 100" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
	<defs>
		<linearGradient id="sky-{id}" x1="0" y1="0" x2="0" y2="1">
			<stop offset="0" stop-color={scene.sky[0]} />
			<stop offset="1" stop-color={scene.sky[1]} />
		</linearGradient>
		<linearGradient id="ground-{id}" x1="0" y1="0" x2="0" y2="1">
			<stop offset="0" stop-color={ground[0]} />
			<stop offset="1" stop-color={ground[1]} />
		</linearGradient>
		{@render defs?.()}
	</defs>
	<rect width="60" height={horizon + 2} fill="url(#sky-{id})" />
	{#if scene.sun}
		<circle cx={scene.sun.x * 0.6} cy={scene.sun.y * 0.8} r={scene.sun.r * 0.7} fill={scene.sun.color} opacity="0.85" />
	{/if}
	<!-- landscape ridges (100x60 coords) squeezed into the band above the horizon -->
	<g transform="scale(0.6 {horizon / 60})">
		{#each scene.ridges as r}
			<path d={ridgePath(r)} fill={r.color} />
		{/each}
	</g>
	<rect y={horizon} width="60" height={100 - horizon} fill="url(#ground-{id})" />
	{@render props?.(scene.props)}
</svg>

<style>
	svg {
		width: 100%;
		height: 100%;
		display: block;
	}
</style>
