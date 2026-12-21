import { describe, expect, it } from 'vitest';
import { render } from 'svelte/server';
import { Client } from './runtime.svelte.ts';
import Hotspots from './components/Hotspots.svelte';
import InstanceHost from './components/InstanceHost.svelte';
import Affordances from './components/Affordances.svelte';
import Heatcraft from './components/kits/Heatcraft.svelte';
import Groups from './components/Groups.svelte';
import Trade from './components/Trade.svelte';

const aff = (action: string, label: string, target: string | null = null, extra = {}) => ({
	action,
	label,
	target,
	args: {},
	group: 'scene',
	icon: '',
	enabled: true,
	reason: '',
	...extra
});
const fighter = (name: string) => ({
	seat: name,
	side: name,
	name,
	desc: '',
	art: '',
	foe: null,
	hp: 10,
	max_hp: 20,
	energy: 5,
	max_energy: 10,
	statuses: { exposed: 1 },
	cast: name === 'Wolf' ? { technique: 'claw', name: 'Claw', tell: 'crouches.', total: 1, left: 0.5, uninterruptible: false } : null,
	defending: null,
	airborne: false
});

function client(instance: unknown = null, systems: Record<string, unknown> = {}, extra: ReturnType<typeof aff>[] = []) {
	const c = new Client({ storage: null, fetch: (async () => ({}) as Response) as typeof fetch });
	c.content = {
		protocol: 2,
		items: { herb: { name: 'Herb', desc: '' } },
		resources: {},
		actions: {},
		systems: {
			flow: { ranges: ['near', 'far'], energy: 'qi', health: 'hp', techniques: {}, statuses: { exposed: { name: 'Exposed', desc: '' } } },
			heatcraft: { station: 'furnace', raise: 10, lower: 10, drift: [-5, 5], start_heat: 50, recipes: { tea: { ingredients: { herb: 1 }, output: 'herb', station: '' } } }
		}
	};
	c.adopt({
		protocol: 2,
		you: { id: 'u', name: 'Ada', kind: 'p', resources: {}, containers: { bag: { herb: 3 } }, journal: [], journal_end: 0 },
		scene: { id: 'yard', name: 'Yard', desc: '', art: 'yard', tags: {}, exits: [], present: [], chat: [] },
		affordances: [aff('go', 'Gate', 'gate'), aff('craft', 'Brew'), ...extra],
		instance: instance as any,
		systems
	});
	return c;
}

describe('components', () => {
	it('hotspots show only for affordances you have', () => {
		const { body } = render(Hotspots, {
			props: {
				client: client(),
				hotspots: [
					{ label: 'Gate', x: 10, y: 10, action: 'go', target: 'gate' },
					{ label: 'Moon', x: 20, y: 20, action: 'go', target: 'moon' },
					{ label: 'Look', x: 30, y: 30, command: 'look' }
				]
			}
		});
		expect(body).toContain('Gate');
		expect(body).not.toContain('Moon');
		expect(body).toContain('data-command="look"');
	});

	it('affordances render by group', () => {
		const { body } = render(Affordances, { props: { client: client(), group: 'scene' } });
		expect(body).toContain('Gate');
		expect(body).toContain('Brew');
	});

	it('the host shows the Flow kit view for a fight', () => {
		const inst = {
			id: 'flow-1',
			kind: 'flow',
			view: { tick: 1, tick_seconds: 0.5, range: 'far', me: fighter('Ada'), foe: fighter('Wolf'), available: [], locked: false, auto: false, result: null },
			affordances: [aff('use', 'Strike', null, { args: { technique: 'strike' } }), aff('auto', 'Auto', null, { args: { on: true } })],
			outcome: null
		};
		const { body } = render(InstanceHost, { props: { client: client(inst) } });
		expect(body).toContain('Wolf crouches.');
		expect(body).toContain('Strike');
		expect(body).toContain('Exposed');
	});

	it('the heatcraft view offers recipes and ingredients outside a batch, moves inside one', () => {
		const outside = render(Heatcraft, { props: { client: client() } }).body;
		expect(outside).toContain('1 Herb');
		expect(outside).toContain('Brew');
		const batch = {
			id: 'heatcraft-1',
			kind: 'heatcraft',
			view: { recipe: 'tea', heat: 50, band: [40, 60], step: 0, steps: 3, good: 0, drift: 4, history: [] },
			affordances: [aff('tend', 'Raise', null, { args: { move: 'raise' } })],
			outcome: null
		};
		const inside = render(InstanceHost, { props: { client: client(batch) } }).body;
		expect(inside).toContain('data-move="raise"');
	});

	it('groups show members, invites and the server\'s buttons', () => {
		const groups = {
			groups: [
				{
					id: 'party-1', type: 'party', label: 'Party', name: "Ada's Party", role: 'leader', roles: ['leader', 'member'],
					can: { invite: true, kick: true, promote: true }, chat: true,
					members: [
						{ id: 'u', name: 'Ada', role: 'leader', online: true },
						{ id: 'b', name: 'Bo', role: 'member', online: false }
					]
				}
			],
			invites: [{ group: 'guild-1', name: 'Lanterns', type: 'guild', label: 'Guild', by: 'Cy' }]
		};
		const extra = [
			aff('group_leave', "Leave Ada's Party", 'party-1', { group: 'group' }),
			aff('group_join', 'Join Lanterns', 'guild-1', { group: 'group' }),
			aff('group_decline', 'Decline Lanterns', 'guild-1', { group: 'group' })
		];
		const { body } = render(Groups, { props: { client: client(null, { groups }, extra) } });
		expect(body).toContain("Ada's Party");
		expect(body).toContain('Bo');
		expect(body).toContain('Join Lanterns');
		expect(body).toContain('Decline Lanterns');
		expect(body).toContain("Leave Ada's Party");
		expect(body).toContain('class="kick');
	});

	it('the trade panel shows both offers and your bag', () => {
		const trade = {
			id: 't1',
			you: { id: 'u', name: 'Ada', items: { herb: 1 }, ok: false },
			them: { id: 'b', name: 'Bo', items: {}, ok: true }
		};
		const extra = [aff('trade_confirm', 'Confirm trade', null, { group: 'trade' })];
		const { body } = render(Trade, { props: { client: client(null, { trade }, extra) } });
		expect(body).toContain('1 Herb');
		expect(body).toContain('Confirm trade');
		expect(body).toContain('data-item="herb"');
		expect(render(Trade, { props: { client: client() } }).body).not.toContain('data-trade');
	});
});
