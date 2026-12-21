<script lang="ts">
	// Your groups (party, guild, sect...) and pending invites, from the core
	// "groups" system. Join, decline, leave and form buttons are the server's
	// affordances (labels come from its texts); removing a member uses the
	// group_kick action when your role allows it. Add a game's marks or role
	// controls with the `member` snippet.
	import type { Snippet } from 'svelte';
	import { hue, initial } from '../avatar.ts';
	import type { GroupInfo, GroupMember } from '../protocol.ts';
	import type { Client } from '../runtime.svelte.ts';
	import Affordances from './Affordances.svelte';

	let {
		client,
		member,
		empty = ''
	}: {
		client: Client<any>;
		member?: Snippet<[GroupMember, GroupInfo]>;
		/** Shown when you are in no group and have no invites. */
		empty?: string;
	} = $props();

	const me = $derived(client.you?.id ?? '');
	const groups = $derived(client.groups.groups);
	const invites = $derived(client.groups.invites);
	const forms = $derived(client.affordances.filter((a) => a.action === 'group_create'));
	const answer = (action: string, group: string) =>
		client.affordances.filter((a) => a.action === action && a.target === group);
</script>

<div class="groups">
	{#each invites as inv (inv.group)}
		<div class="invite" data-group={inv.group}>
			<span class="inv-name"><b>{inv.name}</b>{#if inv.by}<small>{inv.by}</small>{/if}</span>
			<Affordances {client} items={[...answer('group_join', inv.group), ...answer('group_decline', inv.group)]} />
		</div>
	{/each}

	{#each groups as g (g.id)}
		<section class="group" data-group={g.id}>
			<header>
				<span class="label">{g.label}</span>
				<b class="name">{g.name}</b>
				<span class="role">{g.role}</span>
			</header>
			<ul>
				{#each g.members as m (m.id)}
					<li class={{ off: !m.online, me: m.id === me }}>
						<span class="face" style="--h:{hue(m.name)}">{initial(m.name)}</span>
						<span class="who">{m.name}</span>
						<small class="role">{m.role}</small>
						{#if member}{@render member(m, g)}{/if}
						{#if g.can.kick && m.id !== me}
							<button class="kick" title={client.actionLabel('group_kick')}
								onclick={() => client.act('group_kick', m.id, { group: g.id })}>✕</button>
						{/if}
					</li>
				{/each}
			</ul>
			<Affordances {client} items={answer('group_leave', g.id)} />
		</section>
	{/each}

	{#if forms.length}<Affordances {client} items={forms} />{/if}
	{#if !groups.length && !invites.length && empty}<p class="empty">{empty}</p>{/if}
</div>

<style>
	.groups {
		display: grid;
		gap: var(--am-gap, 0.6rem);
	}
	.invite,
	header {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		flex-wrap: wrap;
	}
	.inv-name {
		flex: 1;
		display: flex;
		flex-direction: column;
	}
	.label,
	small,
	.role {
		opacity: 0.65;
		font-size: 0.75rem;
	}
	ul {
		list-style: none;
		margin: 0.3rem 0;
		padding: 0;
		display: grid;
		gap: 0.25rem;
	}
	li {
		display: flex;
		align-items: center;
		gap: 0.45rem;
	}
	li.off {
		opacity: 0.5;
	}
	.who {
		flex: 1;
	}
	li.me .who {
		font-weight: 700;
	}
	.face {
		display: grid;
		place-items: center;
		width: 1.5rem;
		height: 1.5rem;
		border-radius: 50%;
		font-size: 0.7rem;
		font-weight: 700;
		color: #fff;
		background: hsl(var(--h) 50% 40%);
	}
	.kick {
		padding: 0 0.4rem;
	}
	.empty {
		opacity: 0.6;
		margin: 0;
	}
</style>
