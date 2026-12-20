<script lang="ts">
	// Default view for a Flow fight (axis_mundial.kits.flow): both fighters'
	// bars, cast bars with tells, statuses, the technique buttons and auto-play,
	// then the result. Games with their own staging replace it and keep the
	// same data: `client.instance` (FlowView), `client.events`, `client.closed`.
	import type { Client } from '../../runtime.svelte.ts';
	import type { Affordance, InstanceMessage } from '../../protocol.ts';
	import { castProgress, type FlowContent, type FlowFighter, type FlowView } from '../../kits/flow.ts';

	let { client, onclose }: { client: Client<any>; onclose?: () => void } = $props();

	const live = $derived(client.instance?.kind === 'flow' ? client.instance : null);
	const ended = $derived(client.closed?.kind === 'flow' ? (client.closed as InstanceMessage<FlowView>) : null);
	const v = $derived((live?.view ?? ended?.view ?? null) as FlowView | null);
	const content = $derived(client.content?.systems.flow as FlowContent | undefined);
	const presses = $derived((live?.affordances ?? []).filter((a) => a.action !== 'auto'));
	const auto = $derived(live?.affordances.find((a) => a.action === 'auto') ?? null);
	const pct = (n: number, m: number) => `${Math.max(0, Math.min(100, (n / Math.max(1, m)) * 100))}%`;
	const status = (id: string) => content?.statuses[id]?.name ?? id;

	function press(a: Affordance) {
		client.press(a, { fast: true });
	}
	function close() {
		client.dismiss();
		onclose?.();
	}
	const results: Record<string, string> = { won: 'Victory', lost: 'Defeat', fled: 'Escaped', escaped: 'It got away' };
</script>

{#snippet fighter(f: FlowFighter, side: string)}
	<div class="fighter {side}">
		<div class="name">{f.name}</div>
		<div class="bar health"><span style="width:{pct(f.hp, f.max_hp)}"></span><em>{Math.round(f.hp)}</em></div>
		<div class="bar energy"><span style="width:{pct(f.energy, f.max_energy)}"></span><em>{Math.round(f.energy)}</em></div>
		{#if f.cast}
			<div class={['cast', { hard: f.cast.uninterruptible }]}>
				<span style="width:{castProgress(f.cast) * 100}%"></span><em>{f.cast.name}</em>
			</div>
			{#if f.cast.tell && side === 'foe'}<p class="tell">{f.name} {f.cast.tell}</p>{/if}
		{/if}
		<div class="statuses">
			{#each Object.keys(f.statuses) as s}<span class="status">{status(s)}</span>{/each}
		</div>
	</div>
{/snippet}

{#if v}
	<section class="flow-fight" data-range={v.range}>
		<div class="range">{v.range}</div>
		{@render fighter(v.foe, 'foe')}
		{@render fighter(v.me, 'me')}
		{#if ended && !live}
			<div class="result {v.result ?? ''}">
				<h3>{results[v.result ?? ''] ?? 'Over'}</h3>
				<button onclick={close}>Continue</button>
			</div>
		{:else}
			<div class="techniques">
				{#each presses as a (JSON.stringify(a.args))}
					<button class={{ queued: v.me.queued === a.args.technique }}
						disabled={!a.enabled}
						data-technique={String(a.args.technique ?? '')}
						onclick={() => press(a)}>{a.label}</button
					>
				{/each}
			</div>
			{#if auto}
				<label class="auto"
					><input type="checkbox" checked={v.auto} onchange={() => press(auto)} /> {auto.label}</label
				>
			{/if}
		{/if}
	</section>
{/if}

<style>
	.flow-fight {
		display: grid;
		gap: 0.5rem;
	}
	.range {
		text-transform: capitalize;
		opacity: 0.7;
		font-size: 0.8rem;
	}
	.bar,
	.cast {
		position: relative;
		height: 0.7rem;
		background: rgba(127, 127, 127, 0.25);
		border-radius: 4px;
		overflow: hidden;
		margin-top: 2px;
	}
	.bar span,
	.cast span {
		position: absolute;
		inset: 0 auto 0 0;
	}
	.health span {
		background: var(--am-health, #d9534f);
	}
	.energy span {
		background: var(--am-energy, #4a90d9);
	}
	.cast span {
		background: var(--am-cast, #e0b040);
	}
	.cast.hard span {
		background: var(--am-cast-hard, #c0392b);
	}
	.bar em,
	.cast em {
		position: absolute;
		left: 0.3rem;
		top: -0.1rem;
		font-size: 0.65rem;
		font-style: normal;
	}
	.tell {
		margin: 0.2rem 0 0;
		font-size: 0.8rem;
	}
	.statuses {
		display: flex;
		gap: 0.3rem;
		font-size: 0.75rem;
	}
	.techniques {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(6.5rem, 1fr));
		gap: 0.35rem;
	}
	.queued {
		outline: 2px solid var(--am-accent, #ffd27a);
	}
</style>
