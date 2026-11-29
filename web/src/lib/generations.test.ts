import { expect, test } from 'vitest';
import { generations } from './generations.ts';

test('only the newest request is current', () => {
	const gens = generations();
	const load = gens.next();
	expect(load()).toBe(true);
	const skip = gens.next();
	expect(skip()).toBe(true);
	expect(load()).toBe(false); // a late load answer must not overwrite the skip
});

test('stop makes every open request stale', () => {
	const gens = generations();
	const load = gens.next();
	gens.stop();
	expect(load()).toBe(false);
});
