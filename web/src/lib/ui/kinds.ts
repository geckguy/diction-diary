// Finding kinds, as the analyser and the coach name them (models.Finding).
// Each kind is told apart by underline style as well as colour (WCAG 1.4.1).

export const KINDS = [
	'filler',
	'hedge',
	'repetition',
	'restart',
	'overused',
	'starter',
	'other'
] as const;

export type FindingKind = (typeof KINDS)[number];

export const kindInfo: Record<
	FindingKind,
	{ label: string; line: string; meaning: string; sample: string }
> = {
	filler: { label: 'filler', line: 'wavy underline', meaning: 'um, uh, like', sample: 'um' },
	hedge: {
		label: 'hedge',
		line: 'dotted underline',
		meaning: 'I think, kind of, just',
		sample: 'I think'
	},
	repetition: {
		label: 'repetition',
		line: 'double underline',
		meaning: 'the same word twice',
		sample: 'the the'
	},
	restart: {
		label: 'restart',
		line: 'dashed underline',
		meaning: 'a false start',
		sample: 'I was'
	},
	overused: {
		label: 'overused',
		line: 'thick solid underline',
		meaning: 'one word leaned on',
		sample: 'really'
	},
	starter: {
		label: 'starter',
		line: 'solid overline',
		meaning: 'the same opener again',
		sample: 'So'
	},
	other: {
		label: 'other',
		line: 'dotted overline and underline',
		meaning: 'noted by the coach',
		sample: 'thing'
	}
};

export const mmss = (s: number) => {
	const t = Math.max(0, Math.floor(s));
	return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`;
};
