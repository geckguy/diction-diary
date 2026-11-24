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
