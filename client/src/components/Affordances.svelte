<script lang="ts">
	// Buttons for affordances: a group of them (the view's "travel", "scene",
	// an instance's commands...) or a list you pass. Disabled ones show their
	// reason on press. Restyle with the `button` snippet or CSS on `.affordances`.
	import type { Snippet } from 'svelte';
	import type { Affordance } from '../protocol.ts';
	import type { Client } from '../runtime.svelte.ts';

	let {
		client,
		items,
		group,
		fast = false,
		button
	}: {
		client: Client<any>;
		items?: Affordance[];
		group?: string;
		/** Send over the socket without waiting (fight commands). */
		fast?: boolean;
		button?: Snippet<[Affordance, () => void]>;
	} = $props();

	const list = $derived((items ?? client.affordances).filter((a) => group === undefined || a.group === group));
</script>

<div class="affordances">
	{#each list as a (a.action + (a.target ?? '') + JSON.stringify(a.args))}
		{#if button}
			{@render button(a, () => client.press(a, { fast }))}
		{:else}
			<button class={{ disabled: !a.enabled }}
				title={a.enabled ? '' : a.reason}
				data-action={a.action}
				data-target={a.target ?? ''}
				onclick={() => client.press(a, { fast })}
			>
				{#if a.icon}<span class="icon">{a.icon}</span>{/if}{a.label}
			</button>
		{/if}
	{/each}
</div>

<style>
	.affordances {
		display: flex;
		flex-wrap: wrap;
		gap: var(--am-gap, 0.4rem);
	}
	.disabled {
		opacity: 0.5;
	}
	.icon {
		margin-right: 0.3em;
	}
</style>
