import { fireEvent, render, screen, within } from '@testing-library/svelte';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { Stats } from '#lib/api.ts';
import Page from './+page.svelte';

const goto = vi.hoisted(() => vi.fn());
vi.mock('$app/navigation', () => ({ goto }));
const page = vi.hoisted(() => ({ url: new URL('http://127.0.0.1/stats') }));
vi.mock('$app/state', () => ({ page }));

const METRICS = [
	'fillers_candidate_per_min',
	'llm_fillers_confirmed_per_min',
	'wpm',
	'pauses_gt_1s',
	'hedges_per_min',
	'mtld',
	'rubric_clarity',
	'rubric_structure',
	'rubric_concision',
	'rubric_vocabulary',
	'rubric_confidence',
	'rubric_fluency'
];

/** What /api/stats answers with no done session in range. */
const emptyStats = (): Stats => ({
	range: '3m',
	today: '2026-11-25',
	overview: {
		current_streak: 0,
		longest_streak: 0,
		total_sessions: 0,
		total_minutes: 0,
		calendar: []
	},
	trends: { series: Object.fromEntries(METRICS.map((m) => [m, []])), change: {} },
	fillers: { terms: [], retired: [], rising: [] },
	vocabulary: { first_time_words: [], overused: [], suggestions: [] },
	focus: { items: [], rate: null },
	by_format: [],
	by_domain: [],
	retry_uplift: { pairs: 0, mean_delta: null }
});

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });

let fetch: ReturnType<typeof vi.fn>;
let stats: Stats;

beforeEach(() => {
	stats = emptyStats();
	fetch = vi.fn(async () => json(stats));
	vi.stubGlobal('fetch', fetch);
});

afterEach(() => {
	vi.unstubAllGlobals();
	goto.mockReset();
	page.url = new URL('http://127.0.0.1/stats');
});

test("empty payload renders every section's empty state without errors", async () => {
	render(Page);
	await screen.findByText('Your practice calendar fills in as you finish sessions.');
	for (const text of [
		/Fillers per minute are charted after your first session/,
		/Your fillers and hedges are charted here, word by word/,
		'Retired and rising words appear after 10 sessions: we compare your first five with your latest five.',
		/Rare words are listed here the first time you use them/,
		/Words you lean on in three or more sessions/,
		/When the coach suggests a word/,
		/Each review sets a focus for next time/,
		/Mean rubric scores per format appear/,
		/Mean rubric scores per domain appear/,
		/Retry a topic from its feedback page/
	])
		expect(screen.getByText(text)).toBeInTheDocument();
	expect(document.body.textContent).not.toMatch(/NaN|Infinity|undefined/);
	expect(screen.getByRole('link', { name: /History/ })).toHaveAttribute('href', '/history');
});

test('range switch refetches and updates URL', async () => {
	render(Page);
	await screen.findByText('Your practice calendar fills in as you finish sessions.');
	expect(String(fetch.mock.calls.at(-1)![0])).toContain('range=3m');

	await fireEvent.click(screen.getByRole('button', { name: '2 weeks' }));
	await vi.waitFor(() => expect(String(fetch.mock.calls.at(-1)![0])).toContain('range=2w'));
	expect(goto).toHaveBeenLastCalledWith('/stats?range=2w', expect.anything());
	expect(screen.getByRole('button', { name: '2 weeks' })).toHaveAttribute('aria-pressed', 'true');

	// A failed switch leaves no 2-week-labelled 3-month figures: only the error.
	fetch.mockResolvedValueOnce(new Response(JSON.stringify({ error: 'internal' }), { status: 500 }));
	await fireEvent.click(screen.getByRole('button', { name: 'All time' }));
	expect(await screen.findByText('Could not load your stats.')).toBeInTheDocument();
	expect(screen.queryByText('Your practice calendar fills in as you finish sessions.')).toBeNull();
});

test('retired list renders terms, and change notes read by kind of metric', async () => {
	stats.overview.total_sessions = 12;
	stats.fillers.retired = [{ term: 'maybe', kind: 'hedge', before: 23, after: 0 }];
	stats.trends.change = {
		wpm: { first: 100, last: 120, n: 12 },
		rubric_clarity: { first: 2.5, last: 4.4, n: 12 }
	};
	render(Page);
	const list = await screen.findByRole('list', { name: 'Retired' });
	expect(within(list).getByText('maybe')).toBeInTheDocument();
	expect(screen.getByText('Words per minute up 20% since your first sessions')).toBeInTheDocument();
	expect(screen.getByText('Clarity from 2.5 to 4.4 since your first sessions')).toBeInTheDocument();
});

test('focus rate null shows "—"', async () => {
	stats.focus.items = [
		{
			date: '2026-11-24',
			session_id: 3,
			title: 'Start on the point',
			instruction: 'Make your first sentence the claim.',
			verdict: null
		}
	];
	render(Page);
	await screen.findByText('Start on the point');
	const rate = screen.getByText('Follow-through').nextElementSibling!;
	expect(rate).toHaveTextContent('—');
});
