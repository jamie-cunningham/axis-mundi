<script lang="ts">
	// Draws a scene from data: its layers back to front, then the game's props.
	// Built-in layer types are "gradient" and "disc"; a game registers its own
	// (ridges, clouds, parallax art...) in `layers`: type -> component taking
	// { layer, id, index, width, height } and drawing SVG
	// (`<svelte:options namespace="svg" />`). Unknown types are skipped.
	import type { Component, Snippet } from 'svelte';
	import type { DiscLayer, GradientLayer, Layer, Prop, SceneDef } from '../scene.ts';

	export interface LayerProps {
		layer: any;
		id: string;
		index: number;
		width: number;
		height: number;
	}

	let {
		scene,
		id,
		layers = {},
		props,
		defs,
		fit = 'xMidYMid slice'
	}: {
		scene: SceneDef;
		id: string;
		layers?: Record<string, Component<LayerProps>>;
		props?: Snippet<[Prop[]]>;
		defs?: Snippet;
		fit?: string;
	} = $props();

	const w = $derived(scene.width ?? 60);
	const h = $derived(scene.height ?? 100);
	const grad = (l: Layer) => l as GradientLayer;
	const disc = (l: Layer) => l as DiscLayer;
</script>

<svg viewBox="0 0 {w} {h}" preserveAspectRatio={fit} aria-hidden="true">
	<defs>
		{#each scene.layers as l, i}
			{#if l.type === 'gradient'}
				<linearGradient id="{id}-l{i}" x1="0" y1="0" x2="0" y2="1">
					<stop offset="0" stop-color={grad(l).from} />
					<stop offset="1" stop-color={grad(l).to} />
				</linearGradient>
			{/if}
		{/each}
		{@render defs?.()}
	</defs>
	{#each scene.layers as l, i}
		{#if layers[l.type]}
			<!-- (an each over one item binds the component without {@const}, for any Svelte 5) -->
			{#each [layers[l.type]] as Custom}
				<Custom layer={l} {id} index={i} width={w} height={h} />
			{/each}
		{:else if l.type === 'gradient'}
			<rect
				y={grad(l).y ?? 0}
				width={w}
				height={grad(l).h ?? h - (grad(l).y ?? 0)}
				fill="url(#{id}-l{i})"
				opacity={grad(l).o ?? 1}
			/>
		{:else if l.type === 'disc'}
			<circle cx={disc(l).x} cy={disc(l).y} r={disc(l).r} fill={disc(l).color} opacity={disc(l).o ?? 1} />
		{/if}
	{/each}
	{@render props?.(scene.props)}
</svg>

<style>
	svg {
		width: 100%;
		height: 100%;
		display: block;
	}
</style>
