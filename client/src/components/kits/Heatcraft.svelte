<script lang="ts">
	// Default view for the heatcraft kit (axis_mundial.kits.heatcraft): pick
	// ingredients (or a known recipe) and start a batch, then tend the heat
	// each turn to keep it in the band. Move labels come from the server
	// (`heatcraft.raise` / `hold` / `lower` texts), so a game renames them in
	// `[text]`. `ingredients` filters what the picker offers.
	import type { Snippet } from 'svelte';
	import type { Client } from '../../runtime.svelte.ts';
	import type { Bag, InstanceMessage } from '../../protocol.ts';
	import type { HeatcraftContent, HeatcraftView } from '../../kits/heatcraft.ts';

	let {
		client,
		ingredients = () => true,
		title,
		gauge
	}: {
		client: Client<any>;
		ingredients?: (item: string) => boolean;
		title?: Snippet;
		gauge?: Snippet<[HeatcraftView]>;
	} = $props();

	const content = $derived(client.content?.systems.heatcraft as HeatcraftContent | undefined);
	const live = $derived(client.instance?.kind === 'heatcraft' ? client.instance : null);
	const batch = $derived((live?.view ?? null) as HeatcraftView | null);
	const done = $derived(client.closed?.kind === 'heatcraft' ? (client.closed as InstanceMessage<HeatcraftView>) : null);
	const craft = $derived(client.find('craft'));
	const outcome = $derived(done ? (client.you?.journal.at(-1) ?? '') : '');

	let picked = $state<Bag>({});
	const stock = $derived.by(() => {
		const out: Bag = {};
		for (const bag of Object.values(client.you?.containers ?? {}))
			for (const [k, n] of Object.entries(bag)) out[k] = (out[k] ?? 0) + n;
		return out;
	});
	const choices = $derived(Object.keys(stock).filter(ingredients));
	const have = (ing: Bag) => Object.entries(ing).every(([k, n]) => (stock[k] ?? 0) >= n);

	function add(id: string, d: number) {
		picked = { ...picked, [id]: Math.max(0, Math.min(stock[id] ?? 0, (picked[id] ?? 0) + d)) };
	}
	async function start() {
		const want = Object.fromEntries(Object.entries(picked).filter(([, n]) => n > 0));
		client.dismiss();
		await client.act('craft', null, { ingredients: want });
		picked = {};
	}
</script>

<section class="heatcraft">
	{#if title}{@render title()}{/if}
	{#if batch && live}
		{#if gauge}
			{@render gauge(batch)}
		{:else}
			<div class="gauge" aria-label="Heat {batch.heat}">
				<div class="band" style="bottom:{batch.band[0]}%; height:{batch.band[1] - batch.band[0]}%"></div>
				<div class="heat" style="height:{batch.heat}%"></div>
				<div class="drift" style="bottom:{Math.max(0, Math.min(100, batch.heat + batch.drift))}%"></div>
			</div>
		{/if}
		<div class="steps">
			{#each Array(batch.steps) as _, i}
				<span class={['pip', { ok: batch.history[i]?.ok, bad: batch.history[i] && !batch.history[i].ok, now: i === batch.step }]}></span>
			{/each}
		</div>
		<div class="moves">
			{#each live.affordances as a (JSON.stringify(a.args))}
				<button data-move={String(a.args.move ?? '')} onclick={() => client.press(a)}>{a.label}</button>
			{/each}
		</div>
	{:else}
		{#if done}
			<p class="outcome">{outcome} <small>({done.view.good}/{done.view.steps})</small></p>
		{/if}
		<div class="recipes">
			{#each Object.entries(content?.recipes ?? {}) as [id, r] (id)}
				<button class={['recipe', { can: have(r.ingredients) }]} onclick={() => (picked = { ...r.ingredients })}>
					<b>{client.itemName(r.output)}</b>
					<span>{Object.entries(r.ingredients).map(([k, n]) => `${n} ${client.itemName(k)}`).join(' + ')}</span>
				</button>
			{/each}
		</div>
		<div class="pick">
			{#each choices as id (id)}
				<div class="ingredient">
					<span>{client.itemName(id)} <small>×{stock[id]}</small></span>
					<button onclick={() => add(id, -1)} aria-label="Less">−</button>
					<b>{picked[id] ?? 0}</b>
					<button onclick={() => add(id, 1)} aria-label="More">+</button>
				</div>
			{/each}
		</div>
		<button class="start" disabled={!craft?.enabled || !Object.values(picked).some((n) => n > 0)} onclick={start}>
			{craft?.label ?? 'Craft'}
		</button>
	{/if}
</section>

<style>
	.heatcraft {
		display: grid;
		gap: 0.6rem;
	}
	.gauge {
		position: relative;
		width: 2.5rem;
		height: 10rem;
		background: rgba(127, 127, 127, 0.2);
		border-radius: 6px;
		overflow: hidden;
	}
	.band {
		position: absolute;
		left: 0;
		right: 0;
		background: var(--am-band, rgba(80, 200, 120, 0.35));
	}
	.heat {
		position: absolute;
		left: 30%;
		right: 30%;
		bottom: 0;
		background: var(--am-heat, #e06030);
	}
	.drift {
		position: absolute;
		left: 0;
		right: 0;
		height: 2px;
		background: var(--am-accent, #ffd27a);
	}
	.steps {
		display: flex;
		gap: 0.25rem;
	}
	.pip {
		width: 0.7rem;
		height: 0.7rem;
		border-radius: 50%;
		background: rgba(127, 127, 127, 0.35);
	}
	.pip.ok {
		background: #4caf50;
	}
	.pip.bad {
		background: #c0392b;
	}
	.pip.now {
		outline: 2px solid var(--am-accent, #ffd27a);
	}
	.moves,
	.recipes,
	.pick {
		display: grid;
		gap: 0.35rem;
	}
	.moves {
		grid-template-columns: repeat(3, 1fr);
	}
	.recipe {
		display: flex;
		flex-direction: column;
		text-align: left;
		opacity: 0.6;
	}
	.recipe.can {
		opacity: 1;
	}
	.ingredient {
		display: grid;
		grid-template-columns: 1fr auto 2rem auto;
		align-items: center;
		gap: 0.3rem;
	}
</style>
