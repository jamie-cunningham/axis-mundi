<script lang="ts">
	// The trade you are in (core "trade" system): what each side gives, a
	// picker for your own offer from one container, and the server's Confirm
	// and Cancel affordances. Shows nothing when you aren't trading; start a
	// trade with the "Trade with ..." affordances (group "people").
	import type { Snippet } from 'svelte';
	import type { Client } from '../runtime.svelte.ts';
	import Affordances from './Affordances.svelte';

	let {
		client,
		container = 'bag',
		filter = () => true,
		title
	}: {
		client: Client<any>;
		/** Must match the server's `[settings.trade] container`. */
		container?: string;
		/** Which of your items may be offered. */
		filter?: (item: string) => boolean;
		title?: Snippet<[string]>;
	} = $props();

	const t = $derived(client.trade);
	const bag = $derived(
		Object.entries(client.you?.containers[container] ?? {}).filter(([i, q]) => q > 0 && filter(i))
	);
	let draft = $state<Record<string, number>>({});
	let tradeId = $state('');
	$effect.pre(() => {
		if (t && t.id !== tradeId) {
			tradeId = t.id;
			draft = { ...t.you.items };
		}
	});
	const changed = $derived(
		!!t && JSON.stringify(Object.entries(draft).filter(([, q]) => q > 0).sort()) !==
			JSON.stringify(Object.entries(t.you.items).sort())
	);
	const step = (item: string, have: number, d: number) => {
		draft[item] = Math.max(0, Math.min(have, (draft[item] ?? 0) + d));
	};
	const send = () => client.offer(Object.fromEntries(Object.entries(draft).filter(([, q]) => q > 0)));
	const list = (items: Record<string, number>) =>
		Object.entries(items).map(([i, q]) => `${q} ${client.itemName(i)}`).join(', ');
</script>

{#if t}
	<div class="trade" data-trade={t.id}>
		{#if title}{@render title(t.them.name)}{:else}<h3>{t.them.name}</h3>{/if}
		<div class="sides">
			<div class={['side', 'them', { ok: t.them.ok }]}>
				<b>{t.them.name}</b>{#if t.them.ok}<span class="tick">✓</span>{/if}
				<p>{list(t.them.items) || '—'}</p>
			</div>
			<div class={['side', 'you', { ok: t.you.ok }]}>
				<b>{client.you?.name}</b>{#if t.you.ok}<span class="tick">✓</span>{/if}
				<p>{list(t.you.items) || '—'}</p>
			</div>
		</div>
		<ul class="picker">
			{#each bag as [item, have] (item)}
				<li data-item={item}>
					<span class="nm">{client.itemName(item)}</span>
					<button class="minus" onclick={() => step(item, have, -1)}>−</button>
					<span class="qty">{draft[item] ?? 0}/{have}</span>
					<button class="plus" onclick={() => step(item, have, 1)}>+</button>
				</li>
			{/each}
		</ul>
		<div class="bar">
			<button class="offer" disabled={!changed} onclick={send}>{client.actionLabel('trade_offer')}</button>
			<Affordances {client} group="trade" />
		</div>
	</div>
{/if}

<style>
	.trade {
		display: grid;
		gap: var(--am-gap, 0.5rem);
	}
	h3 {
		margin: 0;
	}
	.sides {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 0.5rem;
	}
	.side {
		border: 1px solid currentColor;
		border-radius: 0.4rem;
		padding: 0.4rem;
		opacity: 0.85;
	}
	.side.ok {
		opacity: 1;
		border-width: 2px;
	}
	.side p {
		margin: 0.3rem 0 0;
		font-size: 0.85rem;
	}
	.picker {
		list-style: none;
		margin: 0;
		padding: 0;
		display: grid;
		gap: 0.25rem;
	}
	.picker li {
		display: flex;
		align-items: center;
		gap: 0.4rem;
	}
	.nm {
		flex: 1;
	}
	.bar {
		display: flex;
		gap: 0.4rem;
		flex-wrap: wrap;
	}
</style>
