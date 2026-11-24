// The words around transcript marks: each mark's own note, and the coach's notes
// gathered in the margin.

import type { Finding } from '#lib/api.ts';
import { kindInfo, type FindingKind } from '#lib/ui/kinds.ts';
import { kindOf, type Mark } from './marks.ts';

const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

const VERDICT: Record<Mark['state'], string> = {
	confirmed: 'coach confirmed',
	added: 'added by the coach',
	rejected: 'coach dismissed it',
	unreviewed: 'not reviewed'
};

/** Who found an analyser finding, as the speaker reads it. */
export function foundBy(confidence: Finding['confidence'] | undefined): string {
	if (confidence === 'high') return 'found automatically (sure)';
	if (confidence === 'candidate') return 'found automatically (possible)';
	return 'found automatically';
}

/** One line of a mark's note: who found it, what the coach said, and why. */
export function markLine(m: Mark, findings: Finding[]): string {
	const head = `${capital(kindInfo[m.kind].label)} “${m.term}”`;
	let body: string;
	if (m.source === 'llm') {
		body = 'added by the coach.';
	} else {
		const f = findings.find((x) => x.id === m.findingId);
		body = `${foundBy(f?.confidence)}; ${VERDICT[m.state]}.`;
	}
	return `${head}: ${body}${m.note ? ` ${m.note}` : ''}`;
}

/** A kind's name in a group's lead ("Dismissed as fillers"); null when it adds nothing. */
const PLURAL: Record<FindingKind, string | null> = {
	filler: 'fillers',
	hedge: 'hedges',
	repetition: 'repetitions',
	restart: 'restarts',
	overused: 'overused words',
	starter: 'starters',
	other: null
};

export type CoachNote = { verdict: 'rejected' | 'added'; text: string };

/**
 * The coach's dismissals and additions that carry a note, one line per note text:
 * "Dismissed as fillers: “so”, “like”. Starts the sentence here." Terms run in
 * transcript order. Dismissed groups are left out unless dismissed marks are shown,
 * since they explain marks the transcript hides.
 */
export function coachNotes(findings: Finding[], opts: { showRejected: boolean }): CoachNote[] {
	const groups = new Map<string, { verdict: CoachNote['verdict']; note: string; fs: Finding[] }>();
	for (const f of findings) {
		if (f.verdict !== 'rejected' && f.verdict !== 'added') continue;
		if (f.verdict === 'rejected' && !opts.showRejected) continue;
		const note = f.note?.trim();
		if (!note) continue;
		const key = `${f.verdict}\u0000${note}`;
		const g = groups.get(key) ?? { verdict: f.verdict, note, fs: [] };
		g.fs.push(f);
		groups.set(key, g);
	}
	return [...groups.values()].map((g) => {
		const fs = [...g.fs].sort((a, b) => a.start_idx - b.start_idx);
		const kinds = new Set(fs.map((f) => kindOf(f.kind)));
		const plural = kinds.size === 1 ? PLURAL[[...kinds][0]] : null;
		const verb = g.verdict === 'rejected' ? 'Dismissed' : 'Added';
		const lead = plural ? `${verb} as ${plural}` : verb;
		const terms = fs.map((f) => `“${f.term}”`).join(', ');
		return { verdict: g.verdict, text: `${lead}: ${terms}. ${g.note}` };
	});
}
