<script lang="ts">
	// The floating feed: every line shows briefly, fades out and leaves, so the
	// art stays clear; the toggle opens the full history. Lines come from
	// `Client.feed` (or your own list). Restyle with the `line` snippet and CSS
	// on `.feed`, `.line` and `.line.<kind>`.
	import { tick, type Snippet } from 'svelte';
	import { liveLines, opacity, type FeedTiming } from '../feed.ts';
	import type { FeedLine } from '../runtime.svelte.ts';

	let {
		lines: all,
		timing = { showSeconds: 6, fadeSeconds: 3, maxLines: 5 },
		compact = false,
		compactLines = 2,
		line,
		toggle
	}: {
		lines: FeedLine[];
		timing?: FeedTiming;
		compact?: boolean;
		compactLines?: number;
		line?: Snippet<[FeedLine]>;
		toggle?: Snippet<[boolean, number]>;
	} = $props();

	let expanded = $state(false);
	let now = $state(Date.now());
	let box: HTMLDivElement | undefined = $state();
	$effect(() => {
		const t = setInterval(() => (now = Date.now()), 250);
		return () => clearInterval(t);
	});
	const t = $derived({ ...timing, maxLines: compact ? compactLines : timing.maxLines });
	const lines = $derived(expanded ? all : liveLines(all, now, t));
	let seenUpTo = $state(0);
	const unseen = $derived(all.filter((l) => l.id > seenUpTo && l.kind !== 'ambient').length);
	$effect(() => {
		if (expanded) seenUpTo = all.at(-1)?.id ?? 0;
	});
	$effect(() => {
		lines.length;
		expanded;
		tick().then(() => box?.scrollTo?.({ top: box.scrollHeight }));
	});
	const alpha = (l: FeedLine) => (expanded ? 1 : opacity(l.at, now, t));
</script>

<div class={["feed", { expanded, compact }]}>
	<div class="lines" bind:this={box} aria-live="polite">
		{#each lines as l (l.id)}
			<p class={['line', l.kind]} style="opacity:{alpha(l)}">
				{#if line}
					{@render line(l)}
				{:else}
					{#if l.who}<b>{l.who}</b>{/if}
					{#if l.kind === 'whisper'}<i> whispers{l.to && l.to !== l.who ? ` to ${l.to}` : ''}:</i>{/if}
					<span>{l.text}</span>
				{/if}
			</p>
		{/each}
	</div>
	<button class="toggle" onclick={() => (expanded = !expanded)} aria-label={expanded ? 'Collapse chat' : 'Expand chat'}>
		{#if toggle}
			{@render toggle(expanded, unseen > lines.length ? unseen : 0)}
		{:else}
			{expanded ? '▾' : '💬'}{#if !expanded && unseen > lines.length}<span class="dot"></span>{/if}
		{/if}
	</button>
</div>

<style>
	.feed {
		display: flex;
		align-items: flex-end;
		gap: 0.3rem;
		pointer-events: none;
	}
	.lines {
		flex: 1;
		max-height: 100%;
		overflow-y: auto;
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 0.25rem;
		scrollbar-width: none;
	}
	.expanded .lines {
		pointer-events: auto;
	}
	.line {
		margin: 0;
		white-space: pre-line;
		transition: opacity 0.3s linear;
	}
	.line b {
		margin-right: 0.3rem;
	}
	.toggle {
		position: relative;
		pointer-events: auto;
		flex: none;
	}
	.dot {
		position: absolute;
		top: 2px;
		right: 2px;
		width: 8px;
		height: 8px;
		border-radius: 50%;
		background: var(--am-accent, #ffd27a);
	}
</style>
