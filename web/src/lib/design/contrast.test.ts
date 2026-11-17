// Contrast checks for the three design mocks (Task 16). Tokens are read
// straight from each direction's `--name: light-dark(#light, #dark)` lines,
// so the numbers match what ships. Text pairs need 4.5:1 (WCAG AA); finding
// underlines are non-text marks and need 3:1 (WCAG 1.4.11).
import { readFileSync } from 'node:fs';
import { describe, expect, test } from 'vitest';

type Theme = 'light' | 'dark';

function tokens(file: string): Record<Theme, Record<string, string>> {
	const src = readFileSync(new URL(file, import.meta.url), 'utf8');
	const out: Record<Theme, Record<string, string>> = { light: {}, dark: {} };
	for (const m of src.matchAll(/--([\w-]+):\s*light-dark\((#[0-9a-f]{6}),\s*(#[0-9a-f]{6})\)/gi)) {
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

describe('design direction contrast', () => {
	test('found tokens in every direction', () => {
		for (const d of ['A', 'B', 'C']) expect(rows.some((r) => r.d.endsWith(d))).toBe(true);
	});
	test.each(rows)('$d $theme: $fg $fgHex on $bg $bgHex = $r (needs $min)', ({ r, min }) => {
		expect(Number(r)).toBeGreaterThanOrEqual(min);
	});
});
