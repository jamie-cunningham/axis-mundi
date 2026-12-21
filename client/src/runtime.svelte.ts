// The client runtime: one reactive object per player session. It owns the
// connection (REST + WebSocket, reconnect and resume), mirrors what the server
// says (content, the view, the current instance and its events), keeps the
// feed (chat, journal lines, errors) and turns typed text and taps into
// actions. Components read it; nothing here knows a game's rules.
//
//   const client = new Client<MySystems>({ tokenKey: 'mygame.token' });
//   await client.boot();          // content, then the saved character if any
//   client.press(affordance);     // a button, hotspot or menu entry
//   client.run('go gate');        // typed text: an affordance, or the server's parser

import { matchCommand } from './commands.ts';
import type {
	ActResult,
	Affordance,
	ChatMessage,
	ContentView,
	InstanceEvent,
	InstanceMessage,
	GroupsView,
	InstanceView,
	PresentEntity,
	Registered,
	TradeView,
	View
} from './protocol.ts';

type Systems = Record<string, unknown>;
type Args = Record<string, unknown>;

/** One line of the feed. `kind` is a chat kind ("chat", "whisper", "ambient",
 * "notice"), "journal" (your own log), "error", or anything a game pushes. */
export interface FeedLine {
	id: number;
	kind: string;
	text: string;
	who?: string; // speaker, for chat, whispers and group chat
	to?: string; // listener, for whispers
	group?: string; // group name, for group chat
	at: number; // ms since the epoch (client clock), for fading
}

/** An instance event, numbered so views can tell new ones from seen ones. */
export type NumberedEvent<E = InstanceEvent> = E & { seq: number };

/** The minimum of a WebSocket the runtime uses (tests pass a fake). */
export interface SocketLike {
	readyState: number;
	send(data: string): void;
	close(): void;
	onopen: ((e: unknown) => void) | null;
	onclose: ((e: unknown) => void) | null;
	onmessage: ((e: { data: string }) => void) | null;
}

export interface StorageLike {
	getItem(key: string): string | null;
	setItem(key: string, value: string): void;
	removeItem(key: string): void;
}

export interface ClientOptions {
	/** Server origin, e.g. "https://game.example". Default: this page's origin. */
	base?: string;
	/** Where the login token is kept. */
	tokenKey?: string;
	storage?: StorageLike | null;
	fetch?: typeof fetch;
	socket?: (url: string) => SocketLike;
	/** Journal lines shown in the feed when a saved character loads. */
	backfill?: number;
	feedLimit?: number;
	/** Instance events kept for the current instance. */
	eventLimit?: number;
	/** Reconnect backoff cap, ms. */
	maxRetryMs?: number;
}

type Listener<T> = (value: T) => void;
interface Events<S extends Systems> {
	view: View<S>;
	message: ChatMessage;
	instance: InstanceMessage;
	closed: InstanceMessage;
	error: string;
}

const OPEN = 1;
let feedSeq = 0;
let eventSeq = 0;

export class Client<S extends Systems = Systems> {
	token = $state<string | null>(null);
	content = $state<ContentView | null>(null);
	view = $state<View<S> | null>(null);
	/** Events of the current instance (newest last, capped). */
	events = $state<NumberedEvent[]>([]);
	/** The final message of the instance that closed last (results screens). */
	closed = $state<InstanceMessage | null>(null);
	feed = $state<FeedLine[]>([]);
	connected = $state(false);
	busy = $state(false);

	private opts: Required<Omit<ClientOptions, 'storage' | 'fetch' | 'socket'>> & {
		storage: StorageLike | null;
		fetch: typeof fetch;
		socket: (url: string) => SocketLike;
	};
	private ws: SocketLike | null = null;
	private retry = 0;
	private seenChat = new Set<number>();
	private listeners: { [K in keyof Events<S>]?: Set<Listener<Events<S>[K]>> } = {};
	private msgId = 0;

	constructor(options: ClientOptions = {}) {
		const g = globalThis as { localStorage?: StorageLike; location?: Location };
		this.opts = {
			base: options.base ?? '',
			tokenKey: options.tokenKey ?? 'axis-mundial.token',
			storage: options.storage === undefined ? (g.localStorage ?? null) : options.storage,
			fetch: options.fetch ?? ((...a: Parameters<typeof fetch>) => fetch(...a)),
			socket: options.socket ?? ((url) => new WebSocket(url) as unknown as SocketLike),
			backfill: options.backfill ?? 6,
			feedLimit: options.feedLimit ?? 200,
			eventLimit: options.eventLimit ?? 60,
			maxRetryMs: options.maxRetryMs ?? 10000
		};
	}

	// ----- what the view says --------------------------------------------------
	get you() {
		return this.view?.you ?? null;
	}
	get scene() {
		return this.view?.scene ?? null;
	}
	/** Others in your scene. */
	get present(): PresentEntity[] {
		return this.view?.scene.present ?? [];
	}
	/** What you can do now: the instance's commands inside one, else world actions. */
	get affordances(): Affordance[] {
		return [...(this.view?.instance?.affordances ?? []), ...(this.view?.affordances ?? [])];
	}
	get instance(): InstanceView | null {
		return this.view?.instance ?? null;
	}
	/** Your groups and pending invites (core "groups" system). */
	get groups(): GroupsView {
		return (this.view?.systems.groups as GroupsView | undefined) ?? { groups: [], invites: [] };
	}
	/** The trade you are in, if any (core "trade" system). */
	get trade(): TradeView | null {
		return (this.view?.systems.trade as TradeView | undefined) ?? null;
	}
	/** A system's part of the view. */
	system<K extends keyof S & string>(name: K): S[K] | undefined {
		return this.view?.systems[name] as S[K] | undefined;
	}
	/** The enabled affordance for an action (and target), if any. */
	find(action: string, target: string | null = null): Affordance | undefined {
		return this.affordances.find((a) => a.action === action && (target === null || a.target === target));
	}
	itemName(id: string) {
		return this.content?.items[id]?.name ?? id;
	}
	actionLabel(id: string) {
		return this.content?.actions[id]?.label ?? id;
	}

	// ----- events ----------------------------------------------------------------
	/** Listen to "view", "message", "instance" (every update), "closed" or "error". */
	on<K extends keyof Events<S>>(type: K, fn: Listener<Events<S>[K]>): () => void {
		const all = this.listeners as Record<string, Set<Listener<Events<S>[K]>> | undefined>;
		const set = (all[type] ??= new Set());
		set.add(fn);
		return () => set.delete(fn);
	}
	private fire<K extends keyof Events<S>>(type: K, value: Events<S>[K]) {
		for (const fn of this.listeners[type] ?? []) (fn as Listener<Events<S>[K]>)(value);
	}

	// ----- feed --------------------------------------------------------------------
	push(kind: string, text: string, who?: string, to?: string, group?: string) {
		this.feed.push({ id: ++feedSeq, kind, text, who, to, group, at: Date.now() });
		if (this.feed.length > this.opts.feedLimit) this.feed.splice(0, this.feed.length - this.opts.feedLimit);
		if (kind === 'error') this.fire('error', text);
	}
	private chat(m: ChatMessage) {
		if (m.id) {
			if (this.seenChat.has(m.id)) return;
			this.seenChat.add(m.id);
		}
		const named = m.kind === 'chat' || m.kind === 'whisper' || m.kind === 'group';
		this.push(m.kind || 'chat', m.text, named ? m.name || undefined : undefined, m.to, m.group_name);
	}

	// ----- REST ------------------------------------------------------------------
	/** Call a REST route. Refusals go to the feed as errors and return null. */
	async api<T>(path: string, body?: unknown): Promise<T | null> {
		this.busy = true;
		try {
			const res = await this.opts.fetch(`${this.opts.base}/api/${path}`, {
				method: body === undefined ? 'GET' : 'POST',
				headers: {
					'Content-Type': 'application/json',
					...(this.token ? { Authorization: `Bearer ${this.token}` } : {})
				},
				body: body === undefined ? undefined : JSON.stringify(body)
			});
			const data = await res.json().catch(() => ({}));
			if (res.status === 401) {
				this.logout();
				return null;
			}
			if (!res.ok) {
				this.push('error', data.detail ?? `Request failed (${res.status})`);
				return null;
			}
			return data as T;
		} catch {
			this.push('error', 'Could not reach the server.');
			return null;
		} finally {
			this.busy = false;
		}
	}

	/** Do something and adopt the new view. Waits for the server's answer. */
	async act(action: string, target: string | null = null, args: Args = {}) {
		const out = await this.api<ActResult<S>>('act', { action, target, args });
		if (out) this.adopt(out.view);
		return out;
	}

	/** Do something over the socket without waiting (fight presses). Falls
	 * back to `act` while disconnected. */
	send(action: string, target: string | null = null, args: Args = {}) {
		if (!this.socketOpen()) return void this.act(action, target, args);
		this.raw({ type: 'act', action, target, args, id: ++this.msgId });
	}

	/** Press an affordance (a button, a hotspot, a menu entry). */
	press(a: Affordance, opts: { fast?: boolean } = {}) {
		if (!a.enabled) {
			if (a.reason) this.push('error', a.reason);
			return Promise.resolve(null);
		}
		if (opts.fast) {
			this.send(a.action, a.target, a.args);
			return Promise.resolve(null);
		}
		return this.act(a.action, a.target, a.args);
	}

	/** Typed text: an affordance it names runs at once; anything else goes to
	 * the server's parser (verbs, then the default text action, usually "say"). */
	async run(text: string) {
		const t = text.trim();
		if (!t) return null;
		const hit = matchCommand(t, this.affordances, this.content);
		if (hit) return this.press(hit);
		if (this.socketOpen()) {
			this.raw({ type: 'text', text: t, id: ++this.msgId });
			return null;
		}
		const out = await this.api<ActResult<S>>('act', { text: t });
		if (out) this.adopt(out.view);
		return out;
	}

	say(text: string) {
		return this.send('say', null, { text });
	}
	whisper(to: string, text: string) {
		return this.send('whisper', null, { to, text });
	}
	/** Talk to a group (default: your first group with chat). */
	groupSay(text: string, group = '') {
		return this.send('group_say', null, { text, group });
	}
	/** Set what you give in your current trade. */
	offer(items: Record<string, number>) {
		return this.act('trade_offer', null, { items });
	}

	/** Re-read the view (idle progress accrues on the server). */
	async refresh() {
		const v = await this.api<View<S>>('view');
		if (v) this.adopt(v);
		return v;
	}

	// ----- session ---------------------------------------------------------------
	/** Load content, then the saved character (if any) and connect. */
	async boot() {
		this.content = await this.api<ContentView>('content');
		this.token = this.opts.storage?.getItem(this.opts.tokenKey) ?? null;
		if (!this.token) return false;
		const v = await this.api<View<S>>('view');
		if (!v) return false;
		this.adopt(v, this.opts.backfill);
		this.connect();
		return true;
	}

	async register(name: string) {
		const out = await this.api<Registered<S>>('register', { name });
		if (!out) return false;
		this.token = out.token;
		this.opts.storage?.setItem(this.opts.tokenKey, out.token);
		this.adopt(out.view, out.view.you.journal.length);
		this.connect();
		return true;
	}

	logout() {
		this.opts.storage?.removeItem(this.opts.tokenKey);
		this.token = null;
		this.view = null;
		this.events = [];
		this.closed = null;
		const ws = this.ws;
		this.ws = null;
		ws?.close();
	}

	// ----- websocket -------------------------------------------------------------
	connect() {
		if (!this.token) return;
		const ws = this.opts.socket(this.socketUrl());
		this.ws = ws;
		ws.onopen = () => {
			this.connected = true;
			this.retry = 0;
		};
		ws.onclose = () => {
			if (this.ws !== ws) return;
			this.connected = false;
			if (!this.token) return;
			const wait = Math.min(this.opts.maxRetryMs, 500 * 2 ** this.retry++);
			setTimeout(() => this.ws === ws && this.connect(), wait);
		};
		ws.onmessage = (e) => this.receive(JSON.parse(e.data));
	}

	private socketUrl() {
		const tok = encodeURIComponent(this.token ?? '');
		if (this.opts.base) return `${this.opts.base.replace(/^http/, 'ws')}/ws?token=${tok}`;
		const loc = (globalThis as { location?: Location }).location;
		const proto = loc?.protocol === 'https:' ? 'wss' : 'ws';
		return `${proto}://${loc?.host ?? 'localhost'}/ws?token=${tok}`;
	}

	private socketOpen() {
		return this.ws?.readyState === OPEN;
	}

	private raw(msg: Record<string, unknown>) {
		this.ws?.send(JSON.stringify(msg));
	}

	/** Handle one server message (exposed for tests and custom transports). */
	receive(msg: { type: string; [k: string]: unknown }) {
		switch (msg.type) {
			case 'view':
				this.adopt(msg.view as View<S>);
				break;
			case 'message':
				this.chat(msg as unknown as ChatMessage);
				this.fire('message', msg as unknown as ChatMessage);
				break;
			case 'instance':
				this.onInstance(msg as unknown as InstanceMessage);
				break;
			case 'result':
				if (!msg.ok && msg.error) this.push('error', String(msg.error));
				break;
		}
	}

	/** Adopt a view. `backfill`: past journal lines to show on a fresh start. */
	adopt(v: View<S>, backfill = 0) {
		const seen = this.view?.you.journal_end ?? v.you.journal_end - backfill;
		const prevInstance = this.view?.instance?.id ?? null;
		this.view = v;
		const fresh = Math.min(v.you.journal.length, v.you.journal_end - seen);
		if (fresh > 0) for (const line of v.you.journal.slice(-fresh)) this.push('journal', line);
		for (const m of v.scene.chat) this.chat(m);
		if (v.instance && v.instance.id !== prevInstance) this.startInstance();
		this.fire('view', v);
	}

	private startInstance() {
		this.events = [];
		this.closed = null;
	}

	private onInstance(m: InstanceMessage) {
		if (this.view) {
			if (this.view.instance?.id !== m.id && !m.closed) this.startInstance();
			this.view.instance = m.closed
				? null
				: { id: m.id, kind: m.kind, view: m.view, affordances: m.affordances, outcome: m.outcome };
		}
		for (const e of m.events) this.events.push({ ...e, seq: ++eventSeq });
		if (this.events.length > this.opts.eventLimit) this.events.splice(0, this.events.length - this.opts.eventLimit);
		this.fire('instance', m);
		if (m.closed) {
			this.closed = m;
			this.fire('closed', m);
		}
	}

	/** Forget the last closed instance (after its results screen). */
	dismiss() {
		this.closed = null;
		this.events = [];
	}
}
