// Contrast checks for the three design mocks (Task 16). Tokens are read
// straight from each direction's `--name: light-dark(#light, #dark)` lines,
// so the numbers match what ships. Text pairs need 4.5:1 (WCAG AA); finding
// underlines are non-text marks and need 3:1 (WCAG 1.4.11).
import { readFileSync } from 'node:fs';
import { describe, expect, test } from 'vitest';

type Theme = 'light' | 'dark';

// A variable path keeps Vite from rewriting `new URL()` into an asset URL.
const read = (file: string) => readFileSync(new URL(file, import.meta.url), 'utf8');

function tokens(file: string): Record<Theme, Record<string, string>> {
	const src = read(file);
	const out: Record<Theme, Record<string, string>> = { light: {}, dark: {} };
	const re =
		/--([\w-]+):\s*light-dark\((#[0-9a-f]{6}),\s*(?:var\(--dark-[\w-]+,\s*)?(#[0-9a-f]{6})\)?\)/gi;
	for (const m of src.matchAll(re)) {
		out.light[m[1]] = m[2];
		out.dark[m[1]] = m[3];
	}
	return out;
}

function luminance(hex: string): number {
	const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
	const [r, g, b] = c.map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
	return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function ratio(a: string, b: string): number {
	const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
	return (hi + 0.05) / (lo + 0.05);
}

const KINDS = ['filler', 'hedge', 'repetition', 'restart', 'overused'];

function pairs(t: Record<string, string>): [string, string, number][] {
	const p: [string, string, number][] = [];
	const add = (fg: string, bg: string, min: number) => {
		if (t[fg] && t[bg]) p.push([fg, bg, min]);
	};
	for (const bg of ['bg', 'surface']) {
		add('ink', bg, 4.5);
		add('ink-2', bg, 4.5);
		add('ink-3', bg, 4.5);
		for (const k of KINDS) add(`k-${k}`, bg, 3);
	}
	add('accent', 'bg', 4.5);
	add('on-accent', 'accent', 4.5);
	add('on-stage', 'stage', 4.5);
	add('on-stage-2', 'stage', 4.5);
	add('stage-accent', 'stage', 4.5);
	add('on-stage-accent', 'stage-accent', 4.5);
	for (const k of KINDS) {
		add('ink', `t-${k}`, 4.5);
		add(`k-${k}`, `t-${k}`, 3);
	}
	return p;
}

const rows = (['DirectionA', 'DirectionB', 'DirectionC'] as const).flatMap((d) => {
	const t = tokens(`./${d}.svelte`);
	return (['light', 'dark'] as const).flatMap((theme) =>
		pairs(t[theme]).map(([fg, bg, min]) => ({
			d,
			theme,
			fg,
			bg,
			min,
			fgHex: t[theme][fg],
			bgHex: t[theme][bg],
			r: ratio(t[theme][fg], t[theme][bg]).toFixed(2)
		}))
	);
});

// The dark palette options for A2 (darkA.ts) have stricter targets:
// body text 7:1 on every surface step, secondary and muted text and the
// finding underlines 4.5:1.
const darkSrc = read('./darkA.ts');
const darkRows = [...darkSrc.matchAll(/^\t(d\d): \{([\s\S]*?)^\t\}/gm)].flatMap(([, id, body]) => {
	const t: Record<string, string> = {};
	for (const m of body.matchAll(/'?([\w-]+)'?: '(#[0-9a-f]{6})'/gi)) t[m[1]] = m[2];
	const p: [string, string, number][] = [];
	for (const bg of ['bg', 'surface', 'raised']) {
		p.push(['ink', bg, 7], ['ink-2', bg, 4.5], ['ink-3', bg, 4.5]);
	}
	for (const bg of ['bg', 'surface']) {
		for (const k of KINDS) p.push([`k-${k}`, bg, 4.5]);
		p.push(['accent', bg, 4.5]);
	}
	p.push(['on-accent', 'accent', 4.5], ['on-accent', 'accent-hover', 4.5]);
	return p.map(([fg, bg, min]) => ({
		d: `A2-${id}`,
		theme: 'dark',
		fg,
		bg,
		min,
		fgHex: t[fg],
		bgHex: t[bg],
		r: ratio(t[fg], t[bg]).toFixed(2)
	}));
});

describe('A2 dark palette contrast', () => {
	test('found all three palettes', () => {
		expect(new Set(darkRows.map((r) => r.d)).size).toBe(3);
	});
	test.each(darkRows)('$d: $fg $fgHex on $bg $bgHex = $r (needs $min)', ({ r, min }) => {
		expect(Number(r)).toBeGreaterThanOrEqual(min);
	});
});

describe('design direction contrast', () => {
	test('found tokens in every direction', () => {
		for (const d of ['A', 'B', 'C']) expect(rows.some((r) => r.d.endsWith(d))).toBe(true);
	});
	test.each(rows)('$d $theme: $fg $fgHex on $bg $bgHex = $r (needs $min)', ({ r, min }) => {
		expect(Number(r)).toBeGreaterThanOrEqual(min);
	});
});
