// One way to turn a thrown value into the words a screen shows.
import { ApiError } from '#lib/api.ts';

/** What `message` returns when the request never got an answer. */
export const NETWORK_ERROR = 'Could not reach the server';

/** An API error's code, NETWORK_ERROR for a failed fetch, else the error's own message. */
export function message(e: unknown): string {
	if (e instanceof ApiError) return e.code;
	if (e instanceof TypeError) return NETWORK_ERROR; // fetch rejects with a TypeError
	return e instanceof Error ? e.message : String(e);
}

/**
 * The sentence a screen shows when a request fails: "Could not reach the server."
 * when it never got an answer, else "Could not <what>." Never the raw code.
 * Takes the thrown value, or a string `message` already returned.
 */
export function couldNot(e: unknown, what: string): string {
	const m = typeof e === 'string' ? e : message(e);
	return m === NETWORK_ERROR ? 'Could not reach the server.' : `Could not ${what}.`;
}

/** Why the server refused an upload, for each code POST /api/sessions answers with. */
const UPLOAD_REFUSED: Record<string, string> = {
	audio_required: 'The upload reached the server without its audio, so this take can’t be sent.',
	too_large: 'This take is over the 25 MB upload limit, so it can’t be sent.',
	unsupported_type:
		'The server can’t read this browser’s audio format, so this take can’t be sent.',
	bad_topic: 'The server doesn’t know this take’s topic, so it can’t be sent.',
	bad_parent: 'The session you were trying again no longer exists, so this take can’t be sent.'
};
/** The same causes when the reply had no JSON code (a limit hit before the handler). */
const UPLOAD_REFUSED_STATUS: Record<number, string> = {
	413: UPLOAD_REFUSED.too_large,
	415: UPLOAD_REFUSED.unsupported_type
};

/**
 * What a failed upload says, and whether sending again could help. A 4xx is
 * permanent: the same bytes would be refused the same way, so the way on is a
 * new take. Anything else (a 5xx, no answer) may pass on another try.
 */
export function uploadFailure(e: unknown): { text: string; permanent: boolean } {
	if (e instanceof ApiError && e.status >= 400 && e.status < 500) {
		const why =
			UPLOAD_REFUSED[e.code] ??
			UPLOAD_REFUSED_STATUS[e.status] ??
			'The server refused this take, so it can’t be sent.';
		return { text: `${why} Redo records a new take.`, permanent: true };
	}
	const why =
		e instanceof ApiError
			? ': the server hit an error'
			: message(e) === NETWORK_ERROR
				? ': the server could not be reached'
				: '';
	return { text: `Could not upload the recording${why}. The take is kept.`, permanent: false };
}
