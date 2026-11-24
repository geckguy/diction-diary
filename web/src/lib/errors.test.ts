import { expect, test } from 'vitest';
import { ApiError } from '#lib/api.ts';
import { message, NETWORK_ERROR } from './errors.ts';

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
