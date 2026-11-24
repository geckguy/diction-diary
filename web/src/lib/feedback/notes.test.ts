import { expect, test } from 'vitest';
import type { Finding } from '#lib/api.ts';
import type { Mark } from './marks.ts';
import { coachNotes, markLine } from './notes.ts';

function finding(over: Partial<Finding>): Finding {
	return {
		id: 1,
		kind: 'filler',
		term: 'um',
		start_idx: 0,
		end_idx: 0,
		source: 'python',
		confidence: 'high',
		verdict: 'confirmed',
		note: null,
		...over
	};
}

const mark = (over: Partial<Mark>): Mark => ({
	findingId: 1,
	kind: 'filler',
	state: 'confirmed',
	source: 'python',
	term: 'um',
	note: null,
	...over
});

test('a mark’s note says the analyser found it, in plain words', () => {
	const fs = [
		finding({ id: 1, confidence: 'high' }),
		finding({ id: 2, confidence: 'candidate' }),
		finding({ id: 3, confidence: null })
	];
	expect(markLine(mark({ findingId: 1 }), fs)).toBe(
		'Filler “um”: found automatically (sure); coach confirmed.'
	);
	expect(markLine(mark({ findingId: 2, state: 'unreviewed' }), fs)).toBe(
		'Filler “um”: found automatically (possible); not reviewed.'
	);
	expect(markLine(mark({ findingId: 3, state: 'rejected', note: 'Starts it.' }), fs)).toBe(
		'Filler “um”: found automatically; coach dismissed it. Starts it.'
	);
	for (const f of fs) expect(markLine(mark({ findingId: f.id }), fs)).not.toMatch(/python/i);
});

test('a coach-added mark says so', () => {
	expect(
		markLine(
			mark({
				findingId: null,
				source: 'llm',
				kind: 'overused',
				term: 'great',
				state: 'added',
				note: 'Pick a sharper word.'
			}),
			[]
		)
	).toBe('Overused “great”: added by the coach. Pick a sharper word.');
});

const so = (id: number, term: string, start: number, kind = 'filler') =>
	finding({
		id,
		kind,
		term,
		start_idx: start,
		end_idx: start,
		confidence: 'candidate',
		verdict: 'rejected',
		note: 'Starts the sentence here.'
	});

test('coach notes with the same text are grouped, terms in transcript order', () => {
	const fs = [
		so(5, 'um', 40),
		so(1, 'so', 0),
		so(2, 'like', 10),
		finding({ id: 9, verdict: 'confirmed', note: 'Ignored: confirmed.' }),
		so(3, 'uh', 20),
		so(4, 'like', 30)
	];
	expect(coachNotes(fs, { showRejected: true })).toEqual([
		{
			verdict: 'rejected',
			text: 'Dismissed as fillers: “so”, “like”, “uh”, “like”, “um”. Starts the sentence here.'
		}
	]);
});

test('dismissed groups show only while dismissed marks are shown', () => {
	const fs = [
		so(1, 'so', 0),
		finding({
			id: null,
			source: 'llm',
			kind: 'overused',
			term: 'great',
			start_idx: 7,
			end_idx: 7,
			confidence: null,
			verdict: 'added',
			note: 'Pick a sharper word.'
		})
	];
	expect(coachNotes(fs, { showRejected: false })).toEqual([
		{ verdict: 'added', text: 'Added as overused words: “great”. Pick a sharper word.' }
	]);
	expect(coachNotes(fs, { showRejected: true }).map((g) => g.verdict)).toEqual([
		'rejected',
		'added'
	]);
});

test('a group of mixed kinds names no kind; other marks are not pluralised', () => {
	const fs = [so(1, 'so', 0, 'starter'), so(2, 'um', 3, 'filler')];
	expect(coachNotes(fs, { showRejected: true })[0].text).toBe(
		'Dismissed: “so”, “um”. Starts the sentence here.'
	);
	expect(coachNotes([so(1, 'thing', 0, 'whatever')], { showRejected: true })[0].text).toBe(
		'Dismissed: “thing”. Starts the sentence here.'
	);
	expect(coachNotes([so(1, 'I think', 0, 'hedge')], { showRejected: true })[0].text).toBe(
		'Dismissed as hedges: “I think”. Starts the sentence here.'
	);
});

test('the same note under different verdicts stays apart; empty notes are skipped', () => {
	const fs = [
		so(1, 'so', 0),
		{ ...so(2, 'like', 4), verdict: 'added' as const, source: 'llm' as const, id: null },
		{ ...so(3, 'uh', 6), note: null },
		{ ...so(4, 'um', 8), note: '   ' }
	];
	expect(coachNotes(fs, { showRejected: true })).toEqual([
		{ verdict: 'rejected', text: 'Dismissed as fillers: “so”. Starts the sentence here.' },
		{ verdict: 'added', text: 'Added as fillers: “like”. Starts the sentence here.' }
	]);
});
