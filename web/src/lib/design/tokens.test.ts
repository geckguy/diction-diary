// Contrast and completeness checks for tokens.css. Body text needs 7:1 (AAA)
// on every surface step; secondary and muted text, the accent, status colours
// and the finding-kind underlines need 4.5:1, in both themes.
import { readFileSync } from 'node:fs';
import { describe, expect, test } from 'vitest';

// A variable path keeps Vite from rewriting `new URL()` into an asset URL.
const read = (file: string) => readFileSync(new URL(file, import.meta.url), 'utf8');
const css = read('./tokens.css');

function colours(block: string): Record<string, string> {
	const out: Record<string, string> = {};
	for (const m of block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6});/gi)) out[m[1]] = m[2].toLowerCase();
	return out;
}
function blockAfter(selector: string): string {
	const start = css.indexOf(selector);
	if (start < 0) throw new Error(`missing ${selector}`);
	return css.slice(start, css.indexOf('}', start));
}

const light = colours(blockAfter(':root {'));
const darkMedia = colours(blockAfter(":root:not([data-theme='light']) {"));
const dark = colours(blockAfter(":root[data-theme='dark'] {"));

function luminance(hex: string): number {
	const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
	const [r, g, b] = c.map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
	return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function ratio(a: string, b: string): number {
	const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
	return (hi + 0.05) / (lo + 0.05);
}

const KINDS = ['filler', 'hedge', 'repetition', 'restart', 'overused', 'starter', 'other'];
const PAIRS: [string, string, number][] = [];
for (const bg of ['bg', 'surface', 'raised']) {
	PAIRS.push(['ink', bg, 7], ['ink-2', bg, 4.5], ['ink-3', bg, 4.5]);
}
for (const bg of ['bg', 'surface']) {
	PAIRS.push(['accent', bg, 4.5], ['ok', bg, 4.5]);
	for (const k of KINDS) PAIRS.push([`k-${k}`, bg, 4.5]);
}
PAIRS.push(['on-accent', 'accent', 4.5], ['on-accent', 'accent-hover', 4.5]);

const rows = (
	[
		['light', light],
		['dark', dark]
	] as const
).flatMap(([theme, t]) =>
	PAIRS.map(([fg, bg, min]) => ({
		theme,
		fg,
		bg,
		min,
		fgHex: t[fg],
		bgHex: t[bg],
		r: ratio(t[fg], t[bg]).toFixed(2)
	}))
);

describe('tokens.css', () => {
	test('the system-dark block matches the data-theme="dark" block', () => {
		expect(darkMedia).toEqual(dark);
	});
	test('dark --k-restart differs from --ok', () => {
		expect(dark['k-restart']).not.toBe(dark.ok);
	});
	test('every light colour has a dark value', () => {
		expect(Object.keys(dark).sort()).toEqual(Object.keys(light).sort());
	});
	test('every text and mark colour meets its contrast minimum in both themes', () => {
		const low = rows
			.filter(({ r, min }) => !(Number(r) >= min))
			.map(
				({ theme, fg, fgHex, bg, bgHex, r, min }) =>
					`${theme}: ${fg} ${fgHex} on ${bg} ${bgHex} = ${r} (needs ${min})`
			);
		expect(low).toEqual([]);
	});
});
