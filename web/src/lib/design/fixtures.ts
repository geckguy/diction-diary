// Fixture data for the temporary design-direction routes (Task 16).
// Shapes follow the backend: Topic (topics/bank.py), Focus and Finding
// (models.py) and ReviewResponse (coach/schema.py). Step 5 deletes this.

export type FindingKind =
	'filler' | 'hedge' | 'repetition' | 'restart' | 'overused' | 'starter' | 'other';

export interface Topic {
	id: string;
	prompt: string;
	domain: string;
	format: string;
	familiarity: 'known' | 'new';
	primer: string | null;
}

export interface Focus {
	title: string;
	instruction: string;
}

export interface Streak {
	current: number;
	best: number;
	/** The last 28 days, oldest first; true = a session was recorded. */
	days: boolean[];
}

export interface Word {
	index: number;
	text: string;
	start: number;
	end: number;
}

export interface Finding {
	id: number;
	kind: FindingKind;
	term: string;
	start_idx: number;
	end_idx: number; // inclusive
	source: 'python' | 'llm';
	confidence: 'high' | 'candidate' | null;
	verdict: 'confirmed' | 'rejected' | 'added' | null;
	note?: string;
}

export interface Issue {
	title: string;
	quote: string;
	start_idx: number | null;
	end_idx: number | null;
	why: string;
	better_version: string;
}

export interface Rubric {
	clarity: number;
	structure: number;
	concision: number;
	vocabulary: number;
	confidence: number;
	fluency: number;
}

export interface Review {
	gist: string;
	issues: Issue[];
	strengths: { title: string; quote: string | null; note: string }[];
	progress: string;
	focus_followed: 'yes' | 'partly' | 'no' | 'n/a';
	focus_next: Focus;
	rubric: Rubric;
}

export const today = {
	date: 'Tuesday 17 November',
	dayNumber: 7
};

export const topic: Topic = {
	id: 't0002',
	prompt: 'Why do ruins often move us more than the buildings did when they were new?',
	domain: 'philosophy',
	format: 'opinion',
	familiarity: 'known',
	primer: null
};

/** Yesterday's focus, shown as a margin note on Today. */
export const focus: Focus = {
	title: 'Land the first sentence',
	instruction: 'Open with your claim, without “so” or “I think”, then give one reason.'
};

const recorded = [
	1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 1, 1, 0, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1
];
export const streak: Streak = {
	current: 6,
	best: 11,
	days: recorded.map((d) => d === 1)
};

const TRANSCRIPT =
	"So, um, I think ruins move us because they've stopped trying to impress anyone. " +
	"When I visited the, the old abbey near my aunt's village, it was kind of just walls and sky. " +
	'I went, I remember standing where the altar used to be, and it was really quiet, really still, ' +
	'and really, uh, honest. A new building tells you what to feel. Like, a cathedral is basically ' +
	'a machine for awe. But a ruin leaves a gap, and you fill the gap yourself. You picture the roof, ' +
	"the candles, the people, and that picture is yours. I think that's the part that moves us. " +
	"We're not admiring the builders anymore. We're finishing the building in our own heads, " +
	"and that's why it feels personal.";

export const words: Word[] = TRANSCRIPT.split(' ').map((text, index) => ({
	index,
	text,
	start: +(index * 0.42).toFixed(2),
	end: +(index * 0.42 + 0.34).toFixed(2)
}));

const norm = (s: string) =>
	s
		.toLowerCase()
		.replace(/[‘’]/g, "'")
		.replace(/^[^\w']+|[^\w']+$/g, '');

/** Word index of the nth (0-based) occurrence of a phrase, so spans can't drift. */
function at(phrase: string, nth = 0): [number, number] {
	const p = phrase.split(' ').map(norm);
	const t = words.map((w) => norm(w.text));
	let seen = 0;
	for (let i = 0; i + p.length <= t.length; i++) {
		if (p.every((x, k) => t[i + k] === x)) {
			if (seen === nth) return [i, i + p.length - 1];
			seen++;
		}
	}
	throw new Error(`fixture phrase not found: ${phrase} #${nth}`);
}

function finding(
	id: number,
	kind: FindingKind,
	phrase: string,
	nth: number,
	extra: Partial<Finding> = {}
): Finding {
	const [start_idx, end_idx] = at(phrase, nth);
	return {
		id,
		kind,
		term: phrase.toLowerCase(),
		start_idx,
		end_idx,
		source: 'python',
		confidence: null,
		verdict: 'confirmed',
		...extra
	};
}

export const findings: Finding[] = [
	finding(1, 'filler', 'um', 0, { confidence: 'high' }),
	finding(2, 'hedge', 'I think', 0),
	finding(3, 'repetition', 'the the', 0, { term: 'the' }),
	finding(4, 'hedge', 'kind of', 0),
	finding(5, 'hedge', 'just', 0),
	finding(6, 'restart', 'I went I', 0, { term: 'i went, i' }),
	finding(7, 'filler', 'uh', 0, { confidence: 'high' }),
	finding(8, 'filler', 'like', 0, { confidence: 'candidate' }),
	finding(9, 'filler', 'basically', 0, { confidence: 'candidate' }),
	finding(10, 'hedge', 'I think', 1),
	// Added by the coach: Python does not count intensifiers.
	finding(11, 'overused', 'really quiet really still and really', 0, {
		term: 'really',
		source: 'llm',
		verdict: 'added',
		note: 'Three “really”s in one breath flatten the moment. Pick one exact word instead.'
	})
].sort((a, b) => a.start_idx - b.start_idx);

export interface Segment {
	text: string;
	finding: Finding | null;
}

/** The transcript as runs of plain text and flagged spans. */
export function segments(ws: Word[] = words, fs: Finding[] = findings): Segment[] {
	const out: Segment[] = [];
	let buf = '';
	for (let i = 0; i < ws.length;) {
		const f = fs.find((x) => x.start_idx === ws[i].index);
		if (!f) {
			buf += ws[i].text + ' ';
			i++;
			continue;
		}
		if (buf) out.push({ text: buf, finding: null });
		const n = f.end_idx - f.start_idx + 1;
		const parts = ws.slice(i, i + n).map((w) => w.text);
		// Trailing punctuation stays outside the mark, so the underline ends on the word.
		const m = parts[n - 1].match(/^(.*?)([^\w']*)$/) as RegExpMatchArray;
		parts[n - 1] = m[1];
		out.push({ text: parts.join(' '), finding: f });
		buf = m[2] + ' ';
		i += n;
	}
	if (buf.trim()) out.push({ text: buf, finding: null });
	return out;
}

export const review: Review = {
	gist:
		'A strong, original idea, that we finish a ruin in our own heads, held back by a hedged ' +
		'opening and a run of “really” at the moment that mattered most.',
	issues: [
		{
			title: 'The claim arrives wrapped in a hedge',
			quote: "So, um, I think ruins move us because they've stopped trying to impress anyone.",
			...span('So um I think ruins'),
			why: 'Your first sentence is your thesis. Three soft words in front of it tell the listener you are not sure of it yet.',
			better_version: "Ruins move us because they've stopped trying to impress anyone."
		},
		{
			title: 'Intensifiers instead of detail',
			quote: 'it was really quiet, really still, and really, uh, honest',
			...span('it was really quiet really still and really uh honest'),
			why: '“Really” three times reads as one adjective said louder. A precise word lets the listener see the abbey.',
			better_version:
				'it was quiet, so still I could hear the wind in the window arches, and oddly honest'
		},
		{
			title: 'A restart at your best memory',
			quote: 'I went, I remember standing where the altar used to be',
			...span('I went I remember standing where the altar used to be'),
			why: 'The false start breaks the scene just as it opens. Pause instead and start once.',
			better_version: 'I remember standing where the altar used to be'
		}
	],
	strengths: [
		{
			title: 'An image people will remember',
			quote: 'a cathedral is basically a machine for awe',
			note: 'Concrete, surprising and short. Cut “basically” and it lands harder.'
		}
	],
	progress: 'Fewer fillers than last week (3.1 per minute, down from 4.6).',
	focus_followed: 'partly',
	focus_next: {
		title: 'Trade intensifiers for specifics',
		instruction:
			'Each time you reach for “really” or “very”, name one thing you saw or heard instead.'
	},
	rubric: { clarity: 4, structure: 4, concision: 3, vocabulary: 4, confidence: 3, fluency: 3 }
};

function span(phrase: string): { start_idx: number; end_idx: number } {
	const [start_idx, end_idx] = at(phrase);
	return { start_idx, end_idx };
}

export const rubricLabels: Record<keyof Rubric, string> = {
	clarity: 'Clarity',
	structure: 'Structure',
	concision: 'Concision',
	vocabulary: 'Vocabulary',
	confidence: 'Confidence',
	fluency: 'Fluency'
};

/** How each kind is drawn without colour, and what it means. Shared by all directions. */
export const kindInfo: Record<FindingKind, { label: string; line: string; meaning: string }> = {
	filler: { label: 'Filler', line: 'wavy', meaning: 'um, uh, like' },
	hedge: { label: 'Hedge', line: 'dotted', meaning: 'I think, kind of, just' },
	repetition: { label: 'Repetition', line: 'double', meaning: 'the same word twice' },
	restart: { label: 'Restart', line: 'dashed', meaning: 'a false start' },
	overused: { label: 'Overused', line: 'thick solid', meaning: 'one word leaned on' },
	starter: { label: 'Starter', line: 'overline', meaning: 'the same opener' },
	other: { label: 'Other', line: 'thin solid', meaning: 'noted by the coach' }
};

/** Kinds that appear in this fixture, in reading order of first appearance. */
export const usedKinds: FindingKind[] = [...new Set(findings.map((f) => f.kind))];

export const mmss = (s: number) => {
	const t = Math.max(0, Math.floor(s));
	return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`;
};
