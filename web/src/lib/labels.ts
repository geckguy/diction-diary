// Words for the backend's identifiers and dates, shared across the screens.

/** "arts_culture" → "Arts culture": underscores to spaces, first letter up. */
export const words = (v: string) => {
	const s = v.replaceAll('_', ' ');
	return s.charAt(0).toUpperCase() + s.slice(1);
};

/** A session's place in its retry chain: "First", "Retry", then "Retry 2" for attempt 3. */
export const attemptLabel = (attempt: number) =>
	attempt <= 1 ? 'First' : attempt === 2 ? 'Retry' : `Retry ${attempt - 1}`;

/** Domains whose underscore joins two subjects. */
const DOMAIN_LABEL: Record<string, string> = {
	arts_culture: 'Arts and culture',
	business_economics: 'Business and economics',
	nature_environment: 'Nature and environment'
};
export const domainLabel = (d: string) => DOMAIN_LABEL[d] ?? words(d);

/** Efforts whose identifier is not a word. */
const EFFORT_LABEL: Record<string, string> = { xhigh: 'Extra high' };
export const effortLabel = (e: string) => EFFORT_LABEL[e] ?? words(e);

/** An ISO date as a local Date (a bare ISO date parses as UTC). */
export function localDate(iso: string): Date {
	const [y, m, d] = iso.split('-').map(Number);
	return new Date(y, m - 1, d);
}

/** "Tuesday 24 November". */
export function longDate(iso: string): string {
	return localDate(iso).toLocaleDateString('en-GB', {
		weekday: 'long',
		day: 'numeric',
		month: 'long'
	});
}

/** "24 Nov 2026", or "24 Nov" with `year: false`. */
export function day(iso: string, { year = true } = {}): string {
	return localDate(iso).toLocaleDateString('en-GB', {
		day: 'numeric',
		month: 'short',
		...(year ? { year: 'numeric' } : {})
	});
}
