import { expect, test } from 'vitest';
import { pollDelay } from './poll.ts';

test('it polls every second, and the first five failures retry after a second', () => {
	for (let n = 0; n <= 5; n++) expect(pollDelay(n)).toBe(1000);
});

test('then it backs off 2 s, 4 s, 8 s, capped at 10 s', () => {
	expect([6, 7, 8, 9, 20].map(pollDelay)).toEqual([2000, 4000, 8000, 10000, 10000]);
});
