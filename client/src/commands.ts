// Typed commands built from affordances, so anything you can tap you can type.
// "explore", "Quiet Meditation Hall", "go hall", "/use blood qi pill" all
// resolve to an affordance on the client; anything else (chat, whispers,
// commands with free text) goes to the server's parser.

import type { Affordance, ContentView } from './protocol.ts';

const norm = (s: string) =>
	s
		.toLowerCase()
		.replace(/[_\s]+/g, ' ')
		.replace(/^(to |the )+/, '')
		.trim();

/** Does `want` name this affordance's target (by label or id)? */
function names(a: Affordance, want: string, loose: boolean): boolean {
	const label = norm(a.label);
	const target = norm(a.target ?? '');
	if (label === want || target === want) return true;
	return loose && (label.includes(want) || (target !== '' && target.includes(want)));
}

/** The affordance typed text names, or null to let the server parse it. */
export function matchCommand(
	text: string,
	affordances: Affordance[],
	content: Pick<ContentView, 'actions'> | null
): Affordance | null {
	const body = text.trim().replace(/^\//, '');
	if (!body) return null;
	const whole = norm(body);
	const exact = affordances.find((a) => norm(a.label) === whole);
	if (exact) return exact;

	const [first, ...rest] = body.split(/\s+/);
	const verb = first.toLowerCase();
	const arg = norm(rest.join(' '));
	const actions = new Set(
		Object.entries(content?.actions ?? {})
			.filter(([id, a]) => id === verb || a.verbs.includes(verb))
			.map(([id]) => id)
	);
	if (!actions.size) actions.add(verb);
	const mine = affordances.filter((a) => actions.has(a.action));
	if (!mine.length) return null;
	if (!arg) return mine.length === 1 || mine[0].target === null ? mine[0] : null;
	return mine.find((a) => names(a, arg, false)) ?? mine.find((a) => names(a, arg, true)) ?? null;
}

/** Split "Lin Feng are you there" into a name from `names` and the message. */
export function splitName(rest: string, names: string[]): { name: string; text: string } | null {
	const lower = rest.toLowerCase();
	for (const n of [...names].sort((a, b) => b.length - a.length)) {
		const nl = n.toLowerCase();
		if (lower === nl || lower.startsWith(nl + ' ')) {
			const text = rest.slice(n.length).trim();
			return text ? { name: n, text } : null;
		}
	}
	const [name, ...words] = rest.split(/\s+/);
	return name && words.length ? { name, text: words.join(' ') } : null;
}
