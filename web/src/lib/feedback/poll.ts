// How often the Feedback page asks the server for a session.

/** Between polls while the pipeline runs, and after the first few failures. */
export const POLL_MS = 1000;
/** Failures in a row before the wait starts to double. */
const STEADY_FAILURES = 5;
const MAX_MS = 10_000;

/** The wait before the next poll, after `failures` failed polls in a row:
 * 1 s for the first five, then 2 s, 4 s, 8 s, and 10 s from then on. */
export function pollDelay(failures: number): number {
	if (failures <= STEADY_FAILURES) return POLL_MS;
	return Math.min(POLL_MS * 2 ** (failures - STEADY_FAILURES), MAX_MS);
}
