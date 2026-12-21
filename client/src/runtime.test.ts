import { describe, expect, it } from 'vitest';
import { Client, type SocketLike } from './runtime.svelte.ts';

function view(over: Record<string, unknown> = {}) {
	return {
		protocol: 2,
		you: { id: 'u1', name: 'Ada', kind: 'player', resources: {}, containers: {}, journal: ['one', 'two'], journal_end: 2 },
		scene: { id: 'yard', name: 'Yard', desc: '', art: 'yard', tags: {}, exits: [], present: [], chat: [] },
		affordances: [
			{ action: 'explore', label: 'Explore', target: null, args: {}, group: 'scene', icon: '', enabled: true, reason: '' }
		],
		instance: null,
		systems: {},
		...over
	};
}

class FakeSocket implements SocketLike {
	readyState = 0;
	sent: any[] = [];
	onopen: ((e: unknown) => void) | null = null;
	onclose: ((e: unknown) => void) | null = null;
	onmessage: ((e: { data: string }) => void) | null = null;
	send(d: string) {
		this.sent.push(JSON.parse(d));
	}
	close() {
		this.readyState = 3;
	}
	open() {
		this.readyState = 1;
		this.onopen?.({});
	}
	deliver(m: unknown) {
		this.onmessage?.({ data: JSON.stringify(m) });
	}
}

function setup(routes: Record<string, (body: any) => [number, unknown]>) {
	const calls: { path: string; body: any }[] = [];
	const store = new Map<string, string>();
	const sockets: FakeSocket[] = [];
	const client = new Client({
		storage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => void store.set(k, v), removeItem: (k) => void store.delete(k) },
		base: 'http://game.test',
		fetch: (async (url: string, init: RequestInit) => {
			const path = url.replace('http://game.test/api/', '');
			const body = init.body ? JSON.parse(String(init.body)) : undefined;
			calls.push({ path, body });
			const [status, data] = routes[path]?.(body) ?? [404, { detail: 'nope' }];
			return { status, ok: status < 400, json: async () => data } as Response;
		}) as typeof fetch,
		socket: () => {
			const s = new FakeSocket();
			sockets.push(s);
			return s;
		}
	});
	return { client, calls, store, sockets };
}

const content = { protocol: 2, items: {}, resources: {}, actions: { explore: { label: 'Explore', group: 'scene', icon: '', verbs: ['explore'] } }, systems: {} };

describe('Client', () => {
	it('registers, shows the whole journal, keeps the token and connects', async () => {
		const { client, store, sockets } = setup({
			content: () => [200, content],
			register: () => [200, { token: 't0k', id: 'u1', view: view() }]
		});
		expect(await client.boot()).toBe(false);
		expect(await client.register('Ada')).toBe(true);
		expect(store.get('axis-mundial.token')).toBe('t0k');
		expect(client.feed.map((l) => l.text)).toEqual(['one', 'two']);
		expect(sockets).toHaveLength(1);
	});

	it('typed text presses a matching affordance, else goes to the server', async () => {
		const { client, calls, sockets } = setup({
			content: () => [200, content],
			register: () => [200, { token: 't', id: 'u1', view: view() }],
			act: () => [200, { ok: true, reply: {}, view: view({ you: { ...view().you, journal: ['one', 'two', 'found'], journal_end: 3 } }) }]
		});
		await client.boot();
		await client.register('Ada');
		await client.run('explore');
		expect(calls.at(-1)).toEqual({ path: 'act', body: { action: 'explore', target: null, args: {} } });
		expect(client.feed.at(-1)?.text).toBe('found');
		sockets[0].open();
		await client.run('hello all');
		expect(sockets[0].sent.at(-1)).toMatchObject({ type: 'text', text: 'hello all' });
	});

	it('refusals and failed results land in the feed as errors', async () => {
		const { client } = setup({
			content: () => [200, content],
			register: () => [200, { token: 't', id: 'u1', view: view() }],
			act: () => [400, { detail: 'Not here.' }]
		});
		await client.register('Ada');
		await client.act('explore');
		client.receive({ type: 'result', id: 1, ok: false, error: 'Too fast.' });
		expect(client.feed.slice(-2).map((l) => [l.kind, l.text])).toEqual([
			['error', 'Not here.'],
			['error', 'Too fast.']
		]);
	});

	it('follows an instance: events, view updates and the closing message', async () => {
		const { client } = setup({ register: () => [200, { token: 't', id: 'u1', view: view() }] });
		await client.register('Ada');
		const base = { type: 'instance', id: 'flow-1', kind: 'flow', at: 0, outcome: null, affordances: [] };
		client.receive({ ...base, events: [{ type: 'hit', tick: 1 }], view: { hp: 5 }, closed: false });
		expect(client.instance?.view).toEqual({ hp: 5 });
		expect(client.events.map((e) => e.type)).toEqual(['hit']);
		let closedSeen = '';
		client.on('closed', (m) => (closedSeen = m.id));
		client.receive({ ...base, events: [{ type: 'miss', tick: 2 }], view: { hp: 0 }, outcome: 'foes', closed: true });
		expect(client.instance).toBeNull();
		expect(client.closed?.outcome).toBe('foes');
		expect(closedSeen).toBe('flow-1');
		expect(client.events).toHaveLength(2);
		client.dismiss();
		expect(client.closed).toBeNull();
	});

	it('shows each chat line once', async () => {
		const { client } = setup({ register: () => [200, { token: 't', id: 'u1', view: view() }] });
		await client.register('Ada');
		const m = { type: 'message', id: 7, at: 0, kind: 'chat', name: 'Bo', text: 'hi' };
		client.receive(m);
		client.adopt(view({ scene: { ...view().scene, chat: [m] } }) as any);
		expect(client.feed.filter((l) => l.text === 'hi')).toHaveLength(1);
		expect(client.feed.at(-1)?.who).toBe('Bo');
	});

	it('pressing a disabled affordance shows its reason instead', async () => {
		const { client, calls } = setup({ register: () => [200, { token: 't', id: 'u1', view: view() }] });
		await client.register('Ada');
		const n = calls.length;
		await client.press({ action: 'x', label: 'X', target: null, args: {}, group: '', icon: '', enabled: false, reason: 'Not yet.' });
		expect(calls.length).toBe(n);
		expect(client.feed.at(-1)).toMatchObject({ kind: 'error', text: 'Not yet.' });
	});

	it('group chat names the speaker and group; groups and trade read the view', async () => {
		const groups = { groups: [{ id: 'p1', name: "Ada's Party" }], invites: [] };
		const trade = { id: 't1', you: { id: 'u1', name: 'Ada', items: {}, ok: false }, them: { id: 'b', name: 'Bo', items: {}, ok: false } };
		const { client, sockets } = setup({ register: () => [200, { token: 't', id: 'u1', view: view({ systems: { groups, trade } }) }] });
		await client.register('Ada');
		expect(client.groups.groups[0].name).toBe("Ada's Party");
		expect(client.trade?.them.name).toBe('Bo');
		client.receive({ type: 'message', id: 9, at: 0, kind: 'group', name: 'Bo', text: 'ready?', group: 'p1', group_name: "Ada's Party" });
		expect(client.feed.at(-1)).toMatchObject({ kind: 'group', who: 'Bo', group: "Ada's Party" });
		client.receive({ type: 'message', id: 10, at: 0, kind: 'group', name: '', text: 'Bo joins.' });
		expect(client.feed.at(-1)?.who).toBeUndefined();
		sockets[0].open();
		client.groupSay('go');
		expect(sockets[0].sent.at(-1)).toMatchObject({ type: 'act', action: 'group_say', args: { text: 'go', group: '' } });
		client.adopt(view({ you: { ...view().you, journal_end: 2 } }) as any);
		expect(client.groups).toEqual({ groups: [], invites: [] });
		expect(client.trade).toBeNull();
	});
});
