// How a transcript is drawn on the Feedback screen (Decision 6): tokens shown
// the way they were spoken, findings collapsed into marks, and pause markers.

import type { Finding, Word } from '#lib/api.ts';
import { KINDS, type FindingKind } from '#lib/ui/kinds.ts';

export type MarkState = 'confirmed' | 'added' | 'unreviewed' | 'rejected';

export type Mark = {
	findingId: number | null;
	kind: FindingKind;
	state: MarkState;
	source: 'python' | 'llm';
	term: string;
	note: string | null;
};

/** A run of words drawn as one unit: a single plain word, or every word under a set of
 * overlapping findings. `display` is the mark that styles it; `marks` lists them all. */
export type Segment = {
	words: Word[];
	marks: Mark[];
	display: Mark | null;
	/** Seconds of silence just before this segment (≥ 1.0 s, to 0.1 s), or null. */
	pauseBefore: number | null;
};

/** Which kind styles a segment when findings overlap. */
export const KIND_PRIORITY: readonly FindingKind[] = [
	'filler',
	'restart',
	'repetition',
	'hedge',
	'starter',
	'overused',
	'other'
];

/** The transcriber's certain fillers, which it writes as `[UM]`, `[UH]`. A copy of
 * `certain` under `[fillers]` in src/diction_diary/analysis/lexicon.toml; marks.test.ts
 * reads that file and fails if the two drift apart. */
export const CERTAIN_FILLERS = new Set(['um', 'uh', 'uhm', 'er', 'erm', 'hmm', 'mm', 'ah']);

const PAUSE_S = 1.0;
/** Float slack: 3.3 - 2.3 is 0.9999…, and a 1.0 s gap still counts. */
const EPSILON = 1e-6;

const isEdge = (c: string) => /[\p{L}\p{N}[\]]/u.test(c);

/**
 * A token as it is shown. `[UM]` reads "um" (it was spoken); any other fully bracketed
 * token, such as `[breath]`, is nonspeech and shown by its inner word. Punctuation
 * outside the brackets is ignored when classifying, as the analyser does.
 */
export function displayToken(text: string): { text: string; nonspeech: boolean } {
	let start = 0;
	let end = text.length;
	while (start < end && !isEdge(text[start])) start++;
	while (end > start && !isEdge(text[end - 1])) end--;
	const core = text.slice(start, end);
	if (core.length < 2 || core[0] !== '[' || core[core.length - 1] !== ']') {
		return { text, nonspeech: false };
	}
	const inner = core.slice(1, -1).trim().toLowerCase();
	if (CERTAIN_FILLERS.has(inner)) {
		return { text: text.slice(0, start) + inner + text.slice(end), nonspeech: false };
	}
	return { text: inner, nonspeech: true };
}

/** A finding's kind as drawn: a kind the coach invented is `other`. */
export function kindOf(kind: string): FindingKind {
	return (KINDS as readonly string[]).includes(kind) ? (kind as FindingKind) : 'other';
}

function stateOf(verdict: Finding['verdict']): MarkState {
	return verdict === null ? 'unreviewed' : verdict;
}

const rank = (m: Mark) => KIND_PRIORITY.indexOf(m.kind);

export function segments(
	words: Word[],
	findings: Finding[],
	opts: { showRejected: boolean }
): Segment[] {
	const pos = new Map(words.map((w, i) => [w.index, i]));

	// Findings as position ranges; a span that leaves the transcript is dropped.
	const spans: { from: number; to: number; mark: Mark }[] = [];
	for (const f of findings) {
		if (f.verdict === 'rejected' && !opts.showRejected) continue;
		const from = pos.get(f.start_idx);
		const to = pos.get(f.end_idx);
		if (from === undefined || to === undefined || to < from) continue;
		spans.push({
			from,
			to,
			mark: {
				findingId: f.id,
				kind: kindOf(f.kind),
				state: stateOf(f.verdict),
				source: f.source,
				term: f.term,
				note: f.note
			}
		});
	}
	spans.sort((a, b) => a.from - b.from || a.to - b.to);

	// Overlapping spans collapse into one cluster.
	const clusters: { from: number; to: number; marks: Mark[] }[] = [];
	for (const s of spans) {
		const last = clusters.at(-1);
		if (last && s.from <= last.to) {
			last.to = Math.max(last.to, s.to);
			last.marks.push(s.mark);
		} else {
			clusters.push({ from: s.from, to: s.to, marks: [s.mark] });
		}
	}

	// Silences are measured between spoken words, so a [breath] inside one does not
	// hide it. The marker goes where the silence begins: after the last spoken word.
	const pauseAt = new Map<number, number>();
	let prev: number | null = null;
	words.forEach((w, i) => {
		if (displayToken(w.text).nonspeech) return;
		if (prev !== null) {
			const gap = w.start - words[prev].end;
			if (gap >= PAUSE_S - EPSILON) pauseAt.set(prev + 1, Math.round(gap * 10) / 10);
		}
		prev = i;
	});

	const out: Segment[] = [];
	let c = 0;
	for (let i = 0; i < words.length;) {
		const pauseBefore = pauseAt.get(i) ?? null;
		const cluster = clusters[c];
		if (cluster && cluster.from === i) {
			const marks = [...cluster.marks].sort((a, b) => rank(a) - rank(b));
			const display = marks.find((m) => m.state !== 'rejected') ?? marks[0];
			out.push({ words: words.slice(i, cluster.to + 1), marks, display, pauseBefore });
			i = cluster.to + 1;
			c++;
		} else {
			out.push({ words: [words[i]], marks: [], display: null, pauseBefore });
			i++;
		}
	}
	return out;
}
