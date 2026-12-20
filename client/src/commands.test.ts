import { describe, expect, it } from 'vitest';
import { matchCommand, splitName } from './commands.ts';
import type { Affordance } from './protocol.ts';

const a = (action: string, label: string, target: string | null = null, enabled = true): Affordance => ({
	action,
	label,
	target,
	args: {},
	group: '',
	icon: '',
	enabled,
	reason: enabled ? '' : 'no'
});
const offers = [
	a('go', 'Quiet Meditation Hall', 'meditation_hall'),
	a('go', 'East Gate', 'town_gate'),
	a('explore', 'Explore'),
	a('use', 'Blood Qi Pill', 'blood_qi_pill'),
	a('breakthrough', 'Break through', null, false)
];
const content = {
	actions: {
		go: { label: 'Go', group: 'travel', icon: '', verbs: ['go', 'walk'] },
		explore: { label: 'Explore', group: 'scene', icon: '', verbs: ['explore', 'search'] },
		use: { label: 'Use', group: 'bag', icon: '', verbs: ['use'] },
		say: { label: 'Say', group: '', icon: '', verbs: ['say'] }
	}
};

describe('matchCommand', () => {
	it('matches labels, verbs and targets', () => {
		expect(matchCommand('explore', offers, content)?.action).toBe('explore');
		expect(matchCommand('search', offers, content)?.action).toBe('explore');
		expect(matchCommand('east gate', offers, content)?.target).toBe('town_gate');
		expect(matchCommand('go gate', offers, content)?.target).toBe('town_gate');
		expect(matchCommand('walk to the hall', offers, content)?.target).toBe('meditation_hall');
		expect(matchCommand('/use blood qi pill', offers, content)?.target).toBe('blood_qi_pill');
		expect(matchCommand('go meditation_hall', offers, content)?.target).toBe('meditation_hall');
	});

	it('returns disabled affordances (so their reason shows) and leaves the rest to the server', () => {
		expect(matchCommand('break through', offers, content)?.enabled).toBe(false);
		expect(matchCommand('go', offers, content)).toBeNull(); // which way?
		expect(matchCommand('hello there', offers, content)).toBeNull();
		expect(matchCommand('say hi', offers, content)).toBeNull();
		expect(matchCommand('go moon', offers, content)).toBeNull();
	});
});

describe('splitName', () => {
	it('prefers the longest known name', () => {
		expect(splitName('Lin Feng are you there', ['Lin', 'Lin Feng'])).toEqual({ name: 'Lin Feng', text: 'are you there' });
		expect(splitName('Bo hi', [])).toEqual({ name: 'Bo', text: 'hi' });
		expect(splitName('Bo', ['Bo'])).toBeNull();
	});
});
