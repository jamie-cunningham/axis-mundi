<script lang="ts">
	// Tappable spots placed on scene art (x/y in % of the art box). A hotspot
	// names an action (and target): it shows only while you have that
	// affordance, and pressing it presses the affordance. A hotspot with a
	// `command` instead runs it as typed text. Restyle with the `spot` snippet.
	import type { Snippet } from 'svelte';
	import type { Hotspot } from '../scene.ts';
	import type { Client } from '../runtime.svelte.ts';
	import type { Affordance } from '../protocol.ts';

	let {
		client,
		hotspots,
		spot
	}: {
		client: Client<any>;
		hotspots: Hotspot[];
		spot?: Snippet<[Hotspot, () => void, Affordance | null]>;
	} = $props();

	function offer(h: Hotspot): Affordance | null | undefined {
		if (!h.action) return null; // a command hotspot: always there
		return client.find(h.action, h.target ?? null);
	}
	function press(h: Hotspot, a: Affordance | null) {
		if (a) client.press(a);
		else if (h.command) client.run(h.command);
	}
	const shown = $derived(
		hotspots.map((h) => [h, offer(h)] as const).filter((p): p is readonly [Hotspot, Affordance | null] => p[1] !== undefined)
	);
</script>

{#each shown as [h, a] (h.label + h.x + h.y)}
	{#if spot}
		{@render spot(h, () => press(h, a), a)}
	{:else}
		<button
		 class={['hotspot', { disabled: a && !a.enabled }]}
			style="left:{h.x}%; top:{h.y}%"
			title={a && !a.enabled ? a.reason : h.label}
			data-command={h.command ?? `${h.action}${h.target ? ' ' + h.target : ''}`}
			onclick={() => press(h, a)}
		>
			<span class="orb">{h.icon ?? '✦'}</span>
			<span class="label">{h.label}</span>
		</button>
	{/if}
{/each}

<style>
	.hotspot {
		position: absolute;
		transform: translate(-50%, -50%);
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 2px;
		background: none;
		border: 0;
		padding: 0.2rem;
		cursor: pointer;
		color: var(--am-hotspot-color, #fff);
	}
	.orb {
		display: grid;
		place-items: center;
		width: 2.3rem;
		height: 2.3rem;
		border-radius: 50%;
		background: var(--am-hotspot-bg, rgba(0, 0, 0, 0.45));
		border: 1px solid var(--am-hotspot-border, rgba(255, 255, 255, 0.6));
	}
	.label {
		font-size: 0.72rem;
		background: rgba(0, 0, 0, 0.6);
		border-radius: 999px;
		padding: 0.1rem 0.5rem;
		white-space: nowrap;
	}
	.disabled {
		opacity: 0.55;
	}
</style>
