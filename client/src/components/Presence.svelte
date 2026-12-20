<script lang="ts">
	// Others in your scene, as floating portraits or a list. `onpick` fires on a
	// tap (e.g. start a whisper). `badge` adds a game's marks (fighting,
	// meditating...) from the presence fields its systems add.
	import type { Snippet } from 'svelte';
	import { hue, initial } from '../avatar.ts';
	import type { PresentEntity } from '../protocol.ts';

	let {
		people,
		mode = 'float',
		max = 6,
		onpick,
		badge,
		subtitle,
		empty = 'No one else is here.'
	}: {
		people: PresentEntity[];
		mode?: 'float' | 'list';
		max?: number;
		onpick?: (p: PresentEntity) => void;
		badge?: Snippet<[PresentEntity]>;
		subtitle?: (p: PresentEntity) => string;
		empty?: string;
	} = $props();
</script>

{#if mode === 'float'}
	<div class="presence float">
		{#each people.slice(0, max) as p, i (p.id)}
			<button class="who" style="--h:{hue(p.name)}; --d:{i * 0.7}s" title={p.name} onclick={() => onpick?.(p)}>
				<span class="face">{initial(p.name)}</span>
				{#if badge}<span class="badge">{@render badge(p)}</span>{/if}
				<span class="nm">{p.name}</span>
			</button>
		{/each}
		{#if people.length > max}<span class="more">+{people.length - max}</span>{/if}
	</div>
{:else}
	<div class="presence list">
		{#each people as p (p.id)}
			<button class="row" onclick={() => onpick?.(p)}>
				<span class="face sm" style="--h:{hue(p.name)}">{initial(p.name)}</span>
				<span class="who-txt"><b>{p.name}</b>{#if subtitle}<small>{subtitle(p)}</small>{/if}</span>
				{#if badge}<span>{@render badge(p)}</span>{/if}
			</button>
		{:else}
			<p class="empty">{empty}</p>
		{/each}
	</div>
{/if}

<style>
	.float {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 0.55rem;
	}
	.who {
		position: relative;
		background: none;
		border: 0;
		padding: 0;
		display: flex;
		flex-direction: column;
		align-items: center;
		color: inherit;
	}
	.face {
		display: grid;
		place-items: center;
		width: 2.6rem;
		height: 2.6rem;
		border-radius: 50%;
		font-weight: 700;
		color: #fff;
		background: radial-gradient(circle at 35% 30%, hsl(var(--h) 60% 62%), hsl(var(--h) 55% 30%));
		border: 2px solid hsl(var(--h) 70% 80% / 0.8);
	}
	.face.sm {
		width: 1.8rem;
		height: 1.8rem;
		font-size: 0.8rem;
		flex: none;
	}
	.badge {
		position: absolute;
		top: -0.3rem;
		right: -0.4rem;
		font-size: 0.8rem;
	}
	.nm {
		font-size: 0.62rem;
		max-width: 4rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.list {
		display: grid;
		gap: 0.3rem;
	}
	.row {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		text-align: left;
	}
	.who-txt {
		flex: 1;
		display: flex;
		flex-direction: column;
	}
	.who-txt small {
		opacity: 0.6;
		font-size: 0.7rem;
	}
	.empty {
		opacity: 0.6;
		margin: 0;
	}
</style>
