import { render, screen } from '@testing-library/svelte';
import { afterEach, expect, test, vi } from 'vitest';
import Page from './+page.svelte';

afterEach(() => {
	vi.useRealTimers();
	vi.restoreAllMocks();
});

function failing() {
	const body = {
		ok: false,
		checks: [{ name: 'transcriber_model', ok: false, detail: 'downloading 42%', fix: 'Wait' }]
	};
	return new Response(JSON.stringify(body), { status: 200 });
}

test('the page asks for the deep check once, then polls shallow while failing', async () => {
	vi.useFakeTimers();
	const fetch = vi.fn().mockImplementation(async () => failing());
	globalThis.fetch = fetch;
	render(Page);
	await vi.advanceTimersByTimeAsync(0);
	expect(await screen.findByText('downloading 42%')).toBeInTheDocument();
	await vi.advanceTimersByTimeAsync(3000 * 3);
	const urls = fetch.mock.calls.map((c) => c[0]);
	expect(urls[0]).toBe('/api/health?deep=1');
	expect(urls.slice(1)).toEqual(['/api/health', '/api/health', '/api/health']);
});
