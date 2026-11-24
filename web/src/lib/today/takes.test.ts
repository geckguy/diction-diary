import { expect, test } from 'vitest';
import type { Session } from '#lib/api.ts';
import { groupTakes } from './takes.ts';

const s = (id: number, attempt = 1, parent: number | null = null): Session => ({
	id,
	date: '2026-11-24',
	topic_id: 't1',
	attempt,
	parent_session_id: parent,
	audio_path: `audio/${id}.webm`,
	duration_s: 90,
	status: 'done',
	error: null,
	transcriber: null,
	provider: null,
	model: null,
	created_at: '2026-11-24T12:33:00'
});

const ids = (groups: ReturnType<typeof groupTakes>) =>
	groups.map((g) => [g.head.id, g.retries.map((r) => r.id)]);

test('first takes stand alone, in order', () => {
	expect(ids(groupTakes([s(1), s(2), s(3)]))).toEqual([
		[1, []],
		[2, []],
		[3, []]
	]);
});

test('retries of retries join the first take of their chain', () => {
	expect(ids(groupTakes([s(52), s(53, 2, 52), s(54, 3, 53)]))).toEqual([[52, [53, 54]]]);
});

test('a later retry joins its chain, after a first take that came between', () => {
	expect(ids(groupTakes([s(52), s(54), s(56, 2, 52)]))).toEqual([
		[52, [56]],
		[54, []]
	]);
});

test('a retry of a take from another day heads its own group', () => {
	expect(ids(groupTakes([s(60, 2, 40), s(61, 3, 60)]))).toEqual([[60, [61]]]);
});

test('no sessions, no groups', () => {
	expect(groupTakes([])).toEqual([]);
});
