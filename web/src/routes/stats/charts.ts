// The Stats page's Observable Plot charts. Each takes the width and token colours
// Chart passes in, so marks are ink on paper or slate with Rule-coloured grids,
// kind colours only for kind series, and the type is Newsreader (DESIGN.md, Stats).
import * as Plot from '@observablehq/plot';
import { day, localDate } from '#lib/labels.ts';

export type ChartInput = { width: number; colors: Record<string, string> };

/** The svg's own style: Plot defaults to system-ui at 10px on white. */
const STYLE =
	'font-family: var(--face-serif); font-size: var(--step--2); color: var(--ink-2); background: transparent; --plot-background: var(--bg); overflow: visible;';

/** How a kind's series line is drawn, so kinds differ by more than colour. Hedge is
 * dotted as in the transcript; filler is solid (a line can't be wavy). */
export const KIND_DASH: Record<string, string | undefined> = {
	filler: undefined,
	hedge: '1.5 3'
};

const short = (iso: string | undefined) => (iso ? day(iso, { year: false }) : '');

/** Session-order x ticks, labelled with each session's date. */
function sessionAxis(dates: string[]) {
	const n = dates.length;
	const at = n <= 1 ? [0] : n === 2 ? [0, 1] : [0, Math.floor((n - 1) / 2), n - 1];
	// Sessions share days: one label per date.
	const ticks = at.filter((i, k) => k === 0 || dates[i] !== dates[at[k - 1]]);
	return {
		domain: [0, Math.max(1, n - 1)],
		ticks,
		tickFormat: (i: number) => short(dates[i]),
		tickSize: 0,
		// Clear of the lowest y label, which sits at the same corner.
		tickPadding: 12,
		label: null
	};
}

export type TrendSeries = {
	name: string;
	points: { session_id: number; date: string; value: number; mean7: number }[];
	/** Dashed and hollow: a secondary series, such as the analyser's candidates. */
	secondary?: boolean;
};

/**
 * Per-session points and the 7-session mean, by session order: sessions share
 * days, so a date axis would stack them. Several series share one order.
 */
export function trend(
	series: TrendSeries[],
	{ width, colors }: ChartInput,
	scale?: { domain: number[]; ticks: number[] }
) {
	const yTicks = scale?.ticks ?? 3;
	const order = new Map<number, string>();
	for (const s of series) for (const p of s.points) order.set(p.session_id, p.date);
	const ids = [...order].sort(([a, da], [b, db]) => (da < db ? -1 : da > db ? 1 : a - b));
	const index = new Map(ids.map(([id], i) => [id, i]));
	const dates = ids.map(([, d]) => d);
	const marks: Plot.Markish[] = [
		Plot.gridY({ stroke: colors.line, strokeOpacity: 1, ticks: yTicks })
	];
	for (const s of series) {
		const data = s.points.map((p) => ({ ...p, i: index.get(p.session_id)! }));
		marks.push(
			Plot.dot(data, {
				x: 'i',
				y: 'value',
				r: 2,
				...(s.secondary
					? { stroke: colors['ink-3'], fill: 'none' }
					: { fill: colors['ink-3'], stroke: 'none' })
			}),
			Plot.line(data, {
				x: 'i',
				y: 'mean7',
				stroke: colors.ink,
				strokeWidth: 1.5,
				strokeDasharray: s.secondary ? '5 3' : undefined,
				curve: 'monotone-x'
			})
		);
	}
	return Plot.plot({
		width,
		height: 130,
		marginTop: 8,
		marginLeft: 32,
		marginRight: 20,
		style: STYLE,
		x: sessionAxis(dates),
		y: {
			domain: scale?.domain ?? spread(series),
			nice: true,
			ticks: yTicks,
			// A 1–5 score's ticks are whole: "3", not "3.0".
			tickFormat: scale ? 'd' : undefined,
			tickSize: 0,
			label: null
		},
		marks
	});
}

/** The values' extent, widened when every value is the same (one session, or a
 * day of identical takes), which would otherwise give Plot an empty scale. */
function spread(series: TrendSeries[]): [number, number] {
	const v = series.flatMap((s) => s.points.flatMap((p) => [p.value, p.mean7]));
	if (v.length === 0) return [0, 1];
	const lo = Math.min(...v);
	const hi = Math.max(...v);
	if (hi > lo) return [lo, hi];
	const pad = Math.abs(lo) * 0.1 || 1;
	return [Math.max(0, lo - pad), hi + pad];
}

export type TermPoint = { session_id: number; date: string; per_min: number | null };

/** One filler or hedge term's uses per minute, session by session. `max` is shared
 * across the terms, so the small multiples compare. */
export function term(
	points: TermPoint[],
	kind: string,
	max: number,
	{ width, colors }: ChartInput
) {
	const data = points.map((p, i) => ({ ...p, i }));
	const stroke = colors[`k-${kind}`] || colors.ink;
	const drawn = data.filter((p) => p.per_min !== null);
	const lone = drawn.length === 1;
	return Plot.plot({
		width,
		height: 110,
		marginTop: 8,
		marginLeft: 32,
		marginRight: 20,
		style: STYLE,
		x: sessionAxis(points.map((p) => p.date)),
		y: { domain: [0, max > 0 ? max : 1], nice: true, ticks: 2, tickSize: 0, label: null },
		marks: [
			Plot.gridY({ stroke: colors.line, strokeOpacity: 1, ticks: 2 }),
			// A line needs two points; a lone session shows as a dot.
			lone ? Plot.dot(drawn, { x: 'i', y: 'per_min', r: 2, fill: stroke, stroke: 'none' }) : null,
			Plot.lineY(data, {
				x: 'i',
				y: 'per_min',
				stroke,
				strokeWidth: 1.5,
				strokeDasharray: KIND_DASH[kind],
				strokeLinecap: 'round',
				curve: 'monotone-x'
			})
		]
	});
}

const CELL = 15;

/** One cell per day from `start` to `today`, a column per week (Monday first),
 * darker on days with more done sessions. */
export function calendar(
	days: { date: string; count: number }[],
	start: string,
	today: string,
	{ width, colors }: ChartInput
) {
	const counts = new Map(days.map((d) => [d.date, d.count]));
	const first = localDate(start);
	const last = localDate(today);
	const lead = (first.getDay() + 6) % 7; // Monday = 0
	const cells: { week: number; weekday: number; date: string; count: number }[] = [];
	const months: Record<number, string> = {};
	for (let n = 0; ; n++) {
		const d = new Date(first.getFullYear(), first.getMonth(), first.getDate() + n);
		if (d > last) break;
		const week = Math.floor((n + lead) / 7);
		const iso = [d.getFullYear(), d.getMonth() + 1, d.getDate()]
			.map((v) => String(v).padStart(2, '0'))
			.join('-');
		// The first column is named too when the next month's label is two weeks off.
		if (d.getDate() === 1 || (n === 0 && d.getDate() <= 15))
			months[week] = d.toLocaleDateString('en-GB', { month: 'short' });
		cells.push({ week, weekday: (d.getDay() + 6) % 7, date: iso, count: counts.get(iso) ?? 0 });
	}
	const weeks = (cells.at(-1)?.week ?? 0) + 1;
	const marginLeft = 32;
	const shade = (c: number) => (c >= 3 ? 1 : c === 2 ? 0.7 : 0.4);
	return Plot.plot({
		width: Math.min(width, marginLeft + weeks * CELL + 4),
		height: 7 * CELL + 24,
		marginTop: 20,
		marginLeft,
		marginRight: 4,
		marginBottom: 4,
		padding: 0.15,
		style: STYLE,
		x: {
			type: 'band',
			domain: Array.from({ length: weeks }, (_, i) => i),
			axis: 'top',
			tickSize: 0,
			tickFormat: (w: number) => months[w] ?? '',
			label: null
		},
		y: {
			type: 'band',
			domain: [0, 1, 2, 3, 4, 5, 6],
			tickSize: 0,
			tickFormat: (d: number) => ['Mon', '', 'Wed', '', 'Fri', '', ''][d],
			label: null
		},
		marks: [
			Plot.cell(cells, {
				x: 'week',
				y: 'weekday',
				fill: (c) => (c.count > 0 ? colors.ink : colors.line),
				fillOpacity: (c) => (c.count > 0 ? shade(c.count) : 1),
				rx: 2,
				title: (c) =>
					`${day(c.date)}: ${c.count === 0 ? 'no sessions' : c.count === 1 ? '1 session' : `${c.count} sessions`}`
			})
		]
	});
}

/** Mean rubric score (1–5) per format or domain, as horizontal bars. */
export function rubricBars(
	rows: { label: string; mean: number; sessions: number }[],
	{ width, colors }: ChartInput
) {
	const marginLeft = Math.min(180, Math.max(...rows.map((r) => r.label.length)) * 7 + 12);
	return Plot.plot({
		width,
		height: rows.length * 26 + 28,
		marginLeft,
		marginRight: 32,
		marginBottom: 24,
		style: STYLE,
		x: { domain: [0, 5], ticks: [0, 1, 2, 3, 4, 5], tickSize: 0, tickFormat: 'd', label: null },
		y: { domain: rows.map((r) => r.label), tickSize: 0, label: null, padding: 0.35 },
		marks: [
			Plot.gridX({ stroke: colors.line, strokeOpacity: 1, ticks: [1, 2, 3, 4, 5] }),
			Plot.barX(rows, { x: 'mean', y: 'label', fill: colors['ink-2'] }),
			Plot.text(rows, {
				x: 'mean',
				y: 'label',
				text: (r) => r.mean.toFixed(1),
				textAnchor: 'start',
				dx: 5,
				fill: colors.ink
			})
		]
	});
}
