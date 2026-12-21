<script lang="ts">
	// Shows the view registered for the current instance's kind (and keeps it
	// up for its results after it closes). Defaults: the Flow and heatcraft kit
	// views. A game passes its own components in `views` (its combat staging,
	// a breath session...); each gets `{ client }`.
	import type { Component, Snippet } from 'svelte';
	import type { Client } from '../runtime.svelte.ts';
	import FlowFight from './kits/FlowFight.svelte';
	import Heatcraft from './kits/Heatcraft.svelte';

	let {
		client,
		views = {},
		fallback
	}: {
		client: Client<any>;
		views?: Record<string, Component<{ client: Client<any> }>>;
		fallback?: Snippet;
	} = $props();

	const all = $derived<Record<string, Component<{ client: Client<any> }>>>({
		flow: FlowFight as Component<{ client: Client<any> }>,
		heatcraft: Heatcraft as Component<{ client: Client<any> }>,
		...views
	});
	const kind = $derived(client.instance?.kind ?? client.closed?.kind ?? null);
</script>

{#if kind && all[kind]}
	{#each [all[kind]] as View (kind)}
		<View {client} />
	{/each}
{:else}
	{@render fallback?.()}
{/if}
