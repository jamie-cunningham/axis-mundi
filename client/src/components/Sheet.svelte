<script lang="ts">
	// A bottom sheet over the scene for panels (inventory, character, crafting, menu...).
	import type { Snippet } from 'svelte';

	let { title, onClose, children }: { title?: string; onClose: () => void; children: Snippet } = $props();
</script>

<div class="scrim" onclick={onClose} role="presentation"></div>
<section class="sheet" aria-label={title}>
	{#if title}
		<header>
			<h3>{title}</h3>
			<button class="ghost" onclick={onClose} aria-label="Close">✕</button>
		</header>
	{/if}
	<div class="body">{@render children()}</div>
</section>

<style>
	.scrim {
		position: absolute;
		inset: 0;
		z-index: 6;
		background: rgba(0, 0, 0, 0.35);
	}
	.sheet {
		position: absolute;
		left: 0;
		right: 0;
		bottom: 0;
		z-index: 7;
		max-height: 72%;
		display: flex;
		flex-direction: column;
		background: #1d1814;
		border-top: 1px solid #4a4038;
		border-radius: 16px 16px 0 0;
		box-shadow: 0 -8px 30px rgba(0, 0, 0, 0.5);
		animation: up 0.25s ease-out;
	}
	header {
		display: flex;
		align-items: center;
		padding: 0.5rem 0.75rem 0;
	}
	h3 {
		flex: 1;
		margin: 0;
		font-size: 1rem;
		font-weight: 600;
	}
	.body {
		overflow-y: auto;
		padding: 0.5rem 0.75rem 0.9rem;
	}
	@keyframes up {
		from {
			transform: translateY(40%);
			opacity: 0;
		}
	}
</style>
