import { expect, test } from 'vitest';
import { ApiError } from '#lib/api.ts';
import { message, NETWORK_ERROR, uploadFailure } from './errors.ts';

test('an API error reads as its code', () => {
	expect(message(new ApiError(500, 'internal'))).toBe('internal');
});

test('a fetch that never got an answer reads as the network error', () => {
	expect(message(new TypeError('Failed to fetch'))).toBe(NETWORK_ERROR);
});

test('any other error reads as its message', () => {
	expect(message(new Error('boom'))).toBe('boom');
});

test('a thrown non-error reads as its string', () => {
	expect(message('odd')).toBe('odd');
	expect(message(42)).toBe('42');
});

// Every code POST /api/sessions can answer with (create_session and the request guard).
test.each([
	[400, 'audio_required', /without its audio/],
	[413, 'too_large', /over the 25 MB upload limit/],
	[415, 'unsupported_type', /can’t read this browser’s audio format/],
	[400, 'bad_topic', /doesn’t know this take’s topic/],
	[400, 'bad_parent', /session you were trying again no longer exists/],
	[403, 'bad_host', /server refused this take/],
	[403, 'bad_origin', /server refused this take/],
	[400, 'something_new', /server refused this take/]
])('a %i %s upload failure is permanent, in plain words', (status, code, copy) => {
	const f = uploadFailure(new ApiError(status, code));
	expect(f.permanent).toBe(true);
	expect(f.text).toMatch(copy);
	expect(f.text).toMatch(/Redo records a new take\.$/);
	expect(f.text).not.toContain(code);
});

test('a non-JSON 413 or 415 still reads as its cause', () => {
	expect(uploadFailure(new ApiError(413, 'Payload Too Large')).text).toMatch(/25 MB/);
	expect(uploadFailure(new ApiError(415, 'Unsupported Media Type')).text).toMatch(/audio format/);
});

test.each([
	['a 500', new ApiError(500, 'internal'), /the server hit an error/],
	['a proxy 502', new ApiError(502, 'Bad Gateway'), /the server hit an error/],
	['a network failure', new TypeError('Failed to fetch'), /the server could not be reached/],
	['anything else', new Error('No recording to send'), /^Could not upload the recording\./]
])('%s is transient: the take is kept for another try', (_, e, copy) => {
	const f = uploadFailure(e);
	expect(f.permanent).toBe(false);
	expect(f.text).toMatch(copy);
	expect(f.text).toMatch(/The take is kept\.$/);
	expect(f.text).not.toMatch(/internal|Bad Gateway|No recording/);
});
