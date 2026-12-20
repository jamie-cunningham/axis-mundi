<script lang="ts">
	// A text input that runs what you type: `intercept` handles a game's own
	// client-side commands first (open a panel, "help"); everything else goes to
	// `Client.run` (an affordance, or the server's parser).
	import type { Client } from '../runtime.svelte.ts';

	let {
		client,
		value = $bindable(''),
		placeholder = 'Say something, or a command',
		id = 'command-bar',
		intercept
	}: {
		client: Client<any>;
		value?: string;
		placeholder?: string;
		id?: string;
		/** Return true when the game handled the text itself. */
		intercept?: (text: string) => boolean | Promise<boolean>;
	} = $props();

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		const text = value.trim();
		value = '';
		if (!text) return;
		if (intercept && (await intercept(text))) return;
		await client.run(text);
	}
</script>

<form class="command-bar" onsubmit={submit}>
	<input {id} bind:value {placeholder} enterkeyhint="send" autocomplete="off" maxlength="300" />
	<button type="submit" aria-label="Send">➤</button>
</form>

<style>
	.command-bar {
		display: flex;
		gap: 0.3rem;
	}
	input {
		flex: 1;
		min-width: 0;
	}
</style>
