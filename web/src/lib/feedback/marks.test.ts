import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, test } from 'vitest';
import type { Finding, Word } from '#lib/api.ts';
import { CERTAIN_FILLERS, displayToken, KIND_PRIORITY, segments } from './marks.ts';

/** Words 0.3 s apart, each 0.2 s long, unless `at` gives a start. */
function words(texts: string[], at: Record<number, number> = {}): Word[] {
	let t = 0;
	return texts.map((text, index) => {
		const start = at[index] ?? t;
		t = start + 0.3;
		return { index, text, start, end: start + 0.2, confidence: null };
	});
}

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

test('[UM] displays um and is speech', () => {
	expect(displayToken('[UM]')).toEqual({ text: 'um', nonspeech: false });
	expect(displayToken('[UH],')).toEqual({ text: 'uh,', nonspeech: false });
	expect(displayToken('So')).toEqual({ text: 'So', nonspeech: false });
});

test('[breath] is nonspeech', () => {
	expect(displayToken('[breath]')).toEqual({ text: 'breath', nonspeech: true });
	expect(displayToken('[laughter].')).toEqual({ text: 'laughter', nonspeech: true });
});

test('overlapping filler+hedge on "kind of" → one segment, display filler, both marks listed', () => {
	const ws = words(['It', 'was', 'kind', 'of', 'fun']);
	const segs = segments(
		ws,
		[
			finding({ id: 1, kind: 'hedge', term: 'kind of', start_idx: 2, end_idx: 3 }),
			finding({ id: 2, kind: 'filler', term: 'kind of', start_idx: 2, end_idx: 3, verdict: null })
		],
		{ showRejected: false }
	);
	expect(segs.map((s) => s.words.map((w) => w.text).join(' '))).toEqual([
		'It',
		'was',
		'kind of',
		'fun'
	]);
	const marked = segs[2];
	expect(marked.display?.kind).toBe('filler');
	expect(marked.marks.map((m) => [m.kind, m.findingId])).toEqual([
		['filler', 2],
		['hedge', 1]
	]);
	expect(segs[0].display).toBeNull();
	expect(segs[0].marks).toEqual([]);
	expect(KIND_PRIORITY).toEqual([
		'filler',
		'restart',
		'repetition',
		'hedge',
		'starter',
		'overused',
		'other'
	]);
});

test('spans that only touch through a chain still collapse into one segment', () => {
	const ws = words(['a', 'b', 'c', 'd']);
	const segs = segments(
		ws,
		[
			finding({ id: 1, kind: 'hedge', start_idx: 0, end_idx: 1 }),
			finding({ id: 2, kind: 'repetition', start_idx: 1, end_idx: 2 })
		],
		{ showRejected: false }
	);
	expect(segs.map((s) => s.words.length)).toEqual([3, 1]);
	expect(segs[0].display?.kind).toBe('repetition');
});

test('null verdict → unreviewed', () => {
	const segs = segments(words(['um', 'so']), [finding({ verdict: null })], {
		showRejected: false
	});
	expect(segs[0].display?.state).toBe('unreviewed');
	const added = segments(
		words(['um', 'so']),
		[finding({ source: 'llm', verdict: 'added', confidence: null, note: 'Leaned on.' })],
		{ showRejected: false }
	);
	expect(added[0].display).toMatchObject({ state: 'added', source: 'llm', note: 'Leaned on.' });
});

test('rejected hidden unless showRejected', () => {
	const ws = words(['So', 'I', 'went']);
	const fs = [finding({ kind: 'starter', term: 'so', verdict: 'rejected', note: 'Fine here.' })];
	expect(segments(ws, fs, { showRejected: false })[0].display).toBeNull();
	const shown = segments(ws, fs, { showRejected: true });
	expect(shown[0].display).toMatchObject({ kind: 'starter', state: 'rejected' });
});

test('a rejected filler never styles a segment over a kept hedge', () => {
	const ws = words(['like', 'I', 'think']);
	const segs = segments(
		ws,
		[
			finding({ id: 1, kind: 'filler', start_idx: 0, end_idx: 0, verdict: 'rejected' }),
			finding({ id: 2, kind: 'hedge', start_idx: 0, end_idx: 2 })
		],
		{ showRejected: true }
	);
	expect(segs).toHaveLength(1);
	expect(segs[0].display).toMatchObject({ kind: 'hedge', state: 'confirmed' });
	expect(segs[0].marks).toHaveLength(2);
});

test('unknown llm kind → other', () => {
	const segs = segments(
		words(['basically']),
		[finding({ kind: 'jargon', source: 'llm', verdict: 'added' })],
		{ showRejected: false }
	);
	expect(segs[0].display?.kind).toBe('other');
});

test('pauseBefore set when gap ≥ 1.0 s, rounded to 0.1', () => {
	// gaps: a→b 0.1 s, b→c exactly 1.0 s (2.3 - 1.3, a float just under 1), c→d 1.84 s
	const ws: Word[] = [
		{ index: 0, text: 'a', start: 1.0, end: 1.2, confidence: null },
		{ index: 1, text: 'b', start: 1.3, end: 2.3, confidence: null },
		{ index: 2, text: 'c', start: 3.3, end: 3.5, confidence: null },
		{ index: 3, text: 'd', start: 5.34, end: 5.5, confidence: null }
	];
	expect(segments(ws, [], { showRejected: false }).map((s) => s.pauseBefore)).toEqual([
		null,
		null,
		1,
		1.8
	]);
});

test('a [breath] inside a silence does not hide the pause', () => {
	const ws: Word[] = [
		{ index: 0, text: 'a', start: 0, end: 0.2, confidence: null },
		{ index: 1, text: '[breath]', start: 0.9, end: 1.1, confidence: null },
		{ index: 2, text: 'b', start: 1.8, end: 2.0, confidence: null }
	];
	// 1.6 s from a to b; the marker sits after a, where the silence begins
	expect(segments(ws, [], { showRejected: false }).map((s) => s.pauseBefore)).toEqual([
		null,
		1.6,
		null
	]);
});

test('span past last word ignored', () => {
	const ws = words(['um', 'so']);
	const segs = segments(
		ws,
		[
			finding({ id: 1, start_idx: 1, end_idx: 5 }),
			finding({ id: 2, start_idx: 9, end_idx: 9 }),
			finding({ id: 3, start_idx: 1, end_idx: 0 })
		],
		{ showRejected: false }
	);
	expect(segs.map((s) => s.display)).toEqual([null, null]);
});

test('words are looked up by index, not position', () => {
	const ws = words(['x', 'y', 'z']).map((w) => ({ ...w, index: w.index + 10 }));
	const segs = segments(ws, [finding({ start_idx: 11, end_idx: 11 })], { showRejected: false });
	expect(segs.map((s) => s.display !== null)).toEqual([false, true, false]);
});

test('a pause inside a multi-word mark is not drawn', () => {
	// "kind of" with 1.5 s between the two words, under one hedge
	const ws = words(['It', 'kind', 'of', 'works'], { 2: 2.1 });
	const segs = segments(ws, [finding({ kind: 'hedge', start_idx: 1, end_idx: 2 })], {
		showRejected: false
	});
	expect(segs.map((s) => s.words.map((w) => w.text).join(' '))).toEqual(['It', 'kind of', 'works']);
	expect(segs.map((s) => s.pauseBefore)).toEqual([null, null, null]);
});

test('CERTAIN_FILLERS matches lexicon.toml [fillers] certain', () => {
	const toml = readFileSync(
		resolve(import.meta.dirname, '../../../../src/diction_diary/analysis/lexicon.toml'),
		'utf8'
	);
	const section = toml.split(/^\[fillers\]\s*$/m)[1]?.split(/^\[/m)[0] ?? '';
	const line = section.match(/^certain\s*=\s*\[(.*)\]\s*$/m);
	expect(line).not.toBeNull();
	const listed = [...line![1].matchAll(/"([^"]*)"/g)].map((m) => m[1]);
	expect(listed.length).toBeGreaterThan(0);
	expect([...CERTAIN_FILLERS].sort()).toEqual([...listed].sort());
});
