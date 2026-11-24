import { expect, test } from 'vitest';
import { noteShift } from './place.ts';

const bounds = { left: 16, right: 384 };

test('a note that fits stays at its mark', () => {
	expect(noteShift({ anchor: 40, width: 200, bounds })).toBe(0);
	expect(noteShift({ anchor: 184, width: 200, bounds })).toBe(0);
});

test('a note that would pass the right edge moves left just enough', () => {
	// 300 + 200 = 500, 116 past the edge
	expect(noteShift({ anchor: 300, width: 200, bounds })).toBe(-116);
});

test('a note wider than the column starts at the column’s left edge', () => {
	expect(noteShift({ anchor: 200, width: 500, bounds })).toBe(16 - 200);
});

test('a mark left of the bounds is pulled in', () => {
	expect(noteShift({ anchor: 4, width: 100, bounds })).toBe(12);
});

test('shifts are whole pixels', () => {
	expect(Number.isInteger(noteShift({ anchor: 300.4, width: 200.3, bounds }))).toBe(true);
	expect(300.4 + noteShift({ anchor: 300.4, width: 200.3, bounds }) + 200.3).toBeLessThanOrEqual(
		bounds.right
	);
});
