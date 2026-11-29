import { fireEvent, render, screen, within } from '@testing-library/svelte';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { SessionList, SessionListItem } from '#lib/api.ts';
import Page from './+page.svelte';

const goto = vi.hoisted(() => vi.fn());
vi.mock('$app/navigation', () => ({ goto }));
const page = vi.hoisted(() => ({ url: new URL('http://127.0.0.1/history') }));
vi.mock('$app/state', () => ({ page }));

const item = (id: number, over: Partial<SessionListItem> = {}): SessionListItem => ({
	id,
	date: '2026-11-24',
	attempt: 1,
	parent_session_id: null,
	status: 'done',
	duration_s: 109,
	topic: { id: 't1', prompt: 'Explain why the sky is blue.', format: 'explain', domain: 'science' },
	wpm: 142,
	fillers_per_min: 3.2,
	rubric_mean: 3.5,
	...over
});

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });

let fetch: ReturnType<typeof vi.fn>;
let list: SessionList;

/** The query string of each GET /api/sessions so far. */
const requests = () =>
	fetch.mock.calls.map(([url]) => new URL(String(url), 'http://127.0.0.1').search);

beforeEach(() => {
	list = { items: [item(7), item(6)], total: 2, page: 1, per_page: 25 };
	fetch = vi.fn(async () => json(list));
	vi.stubGlobal('fetch', fetch);
});

afterEach(() => {
	vi.unstubAllGlobals();
	goto.mockReset();
	page.url = new URL('http://127.0.0.1/history');
});

test('filters write to URL and call listSessions', async () => {
	// An impossible date and an absurd page are dropped like any bad value.
	page.url = new URL('http://127.0.0.1/history?status=done&from=2026-02-30&page=1e20');
	render(Page);
	await screen.findByText('1–2 of 2');
	expect(requests().at(-1)).toBe('?status=done&sort=date&order=desc&page=1&per_page=25');

	await fireEvent.change(screen.getByLabelText('Format'), { target: { value: 'story' } });
	await vi.waitFor(() => expect(requests().at(-1)).toContain('format=story'));
	expect(requests().at(-1)).toContain('status=done');
	expect(goto).toHaveBeenLastCalledWith('/history?format=story&status=done', expect.anything());

	// A failed change drops the previous query's rows rather than showing them under it.
	fetch.mockResolvedValueOnce(new Response('{"error":"internal"}', { status: 500 }));
	await fireEvent.change(screen.getByLabelText('Domain'), { target: { value: 'food' } });
	expect(await screen.findByText('Could not load your sessions.')).toBeInTheDocument();
	expect(screen.queryByRole('table')).toBeNull();
});

test('empty filters are omitted from the request', async () => {
	render(Page);
	await screen.findByText('1–2 of 2');
	const format = screen.getByLabelText('Format');
	await fireEvent.change(format, { target: { value: 'story' } });
	await vi.waitFor(() => expect(requests().at(-1)).toContain('format=story'));

	await fireEvent.change(format, { target: { value: '' } });
	await vi.waitFor(() => expect(requests().at(-1)).not.toContain('format'));
	expect(requests().at(-1)).not.toMatch(/=(&|$)/);
	expect(goto).toHaveBeenLastCalledWith('/history', expect.anything());
});

test('header click toggles order and sets aria-sort', async () => {
	render(Page);
	await screen.findByText('1–2 of 2');
	const date = screen.getByRole('columnheader', { name: /Date/ });
	expect(date).toHaveAttribute('aria-sort', 'descending');

	await fireEvent.click(within(date).getByRole('button'));
	await vi.waitFor(() => expect(requests().at(-1)).toContain('order=asc'));
	expect(date).toHaveAttribute('aria-sort', 'ascending');

	const wpm = screen.getByRole('columnheader', { name: /WPM/ });
	await fireEvent.click(within(wpm).getByRole('button'));
	await vi.waitFor(() => expect(requests().at(-1)).toContain('sort=wpm'));
	expect(wpm).toHaveAttribute('aria-sort', 'descending');
	expect(date).not.toHaveAttribute('aria-sort');
});

test('row Enter opens session', async () => {
	render(Page);
	const cell = await screen.findAllByText('Explain why the sky is blue.');
	await fireEvent.keyDown(cell[1].closest('tr')!, { key: 'Enter' });
	expect(goto).toHaveBeenCalledWith('/sessions/6');
});

test('empty state', async () => {
	list = { items: [], total: 0, page: 1, per_page: 25 };
	render(Page);
	expect(
		await screen.findByText('No sessions yet. Your first one will appear here.')
	).toBeInTheDocument();
	expect(screen.queryByRole('table')).toBeNull();
});

test('clearing filters on an empty page never shows the no-sessions line', async () => {
	page.url = new URL('http://127.0.0.1/history?format=story');
	list = { items: [], total: 0, page: 1, per_page: 25 };
	render(Page);
	await screen.findByText('No sessions match these filters.');

	let release!: (r: Response) => void;
	fetch.mockReturnValueOnce(new Promise<Response>((r) => (release = r)));
	await fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
	await vi.waitFor(() => expect(requests().at(-1)).not.toContain('format'));
	expect(screen.queryByText(/No sessions yet/)).toBeNull();

	release(json({ items: [item(7), item(6)], total: 2, page: 1, per_page: 25 }));
	await screen.findByText('1–2 of 2');
	expect(screen.queryByText(/No sessions yet/)).toBeNull();
});
