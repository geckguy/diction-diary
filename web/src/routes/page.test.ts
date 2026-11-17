import { fireEvent, render, screen } from '@testing-library/svelte';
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

type Check = { name: string; ok: boolean; detail: string; fix: string | null };

function reply(checks: Check[]) {
	return new Response(JSON.stringify({ ok: checks.every((c) => c.ok), checks }), { status: 200 });
}

const ffmpeg: Check = { name: 'ffmpeg', ok: true, detail: '/bin/ffmpeg', fix: null };
const loginChecking: Check = {
	name: 'claude_login',
	ok: false,
	detail: 'checking whether claude is logged in',
	fix: 'Re-check in a moment.'
};
const loginOk: Check = { name: 'claude_login', ok: true, detail: 'logged in', fix: null };
const modelFailing: Check = {
	name: 'transcriber_model',
	ok: false,
	detail: 'downloading 42%',
	fix: 'Wait'
};

test('a pending login keeps polling deep until it settles, then polling stops', async () => {
	vi.useFakeTimers();
	const deepReplies = [
		[ffmpeg, loginChecking],
		[ffmpeg, loginOk]
	];
	const fetch = vi
		.fn()
		.mockImplementation(async (url: string) =>
			url.endsWith('deep=1') ? reply(deepReplies.shift() ?? [ffmpeg, loginOk]) : reply([ffmpeg])
		);
	globalThis.fetch = fetch;
	render(Page);
	expect(await screen.findByText('checking whether claude is logged in')).toBeInTheDocument();
	await vi.advanceTimersByTimeAsync(3000);
	expect(screen.getByText(/All good/)).toHaveTextContent('claude_login');
	expect(screen.queryByText('checking whether claude is logged in')).toBeNull();
	await vi.advanceTimersByTimeAsync(3000 * 5);
	expect(fetch.mock.calls.map((c) => c[0])).toEqual(['/api/health?deep=1', '/api/health?deep=1']);
});

test('Re-check after polling stopped resumes polling when it finds a failure', async () => {
	vi.useFakeTimers();
	let broken = false;
	const fetch = vi
		.fn()
		.mockImplementation(async () =>
			reply(broken ? [ffmpeg, loginOk, modelFailing] : [ffmpeg, loginOk])
		);
	globalThis.fetch = fetch;
	render(Page);
	expect(await screen.findByText(/All good/)).toBeInTheDocument();
	await vi.advanceTimersByTimeAsync(3000 * 3);
	expect(fetch).toHaveBeenCalledTimes(1);
	broken = true;
	await fireEvent.click(screen.getByRole('button', { name: 'Re-check' }));
	expect(await screen.findByText('downloading 42%')).toBeInTheDocument();
	await vi.advanceTimersByTimeAsync(3000 * 2);
	expect(fetch).toHaveBeenCalledTimes(4);
});

test('an older in-flight poll cannot overwrite a newer Re-check result', async () => {
	vi.useFakeTimers();
	const pending: ((r: Response) => void)[] = [];
	globalThis.fetch = vi
		.fn()
		.mockImplementation(() => new Promise<Response>((resolve) => pending.push(resolve)));
	render(Page);
	await vi.advanceTimersByTimeAsync(0);
	await fireEvent.click(screen.getByRole('button', { name: 'Re-check' }));
	expect(pending).toHaveLength(2);
	pending[1](reply([ffmpeg, loginOk])); // the newer Re-check answers first
	await vi.advanceTimersByTimeAsync(0);
	pending[0](reply([ffmpeg, loginOk, modelFailing])); // then the stale first load
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByText(/All good/)).toBeInTheDocument();
	expect(screen.queryByText('downloading 42%')).toBeNull();
});
