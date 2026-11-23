import { fireEvent, render, screen } from '@testing-library/svelte';
import { afterEach, expect, test, vi } from 'vitest';
import Page from './+page.svelte';

// The poll loop itself is pinned in #lib/health.svelte.test.ts; these check the gate.

type Check = { name: string; ok: boolean; detail: string; fix: string | null };

const ffmpeg: Check = { name: 'ffmpeg', ok: true, detail: '/bin/ffmpeg', fix: null };
const installed: Check = { name: 'claude_installed', ok: true, detail: '/bin/claude', fix: null };
const dataDir: Check = { name: 'data_dir', ok: true, detail: 'data', fix: null };
const loginOk: Check = { name: 'claude_login', ok: true, detail: 'logged in', fix: null };
const loginFailing: Check = {
	name: 'claude_login',
	ok: false,
	detail: 'not logged in',
	fix: 'Run claude and log in.'
};
const modelReady: Check = { name: 'transcriber_model', ok: true, detail: 'ready', fix: null };
const modelDownloading: Check = {
	name: 'transcriber_model',
	ok: false,
	detail: 'downloading 42%',
	fix: 'Wait'
};
const modelError: Check = {
	name: 'transcriber_model',
	ok: false,
	detail: 'error: out of memory',
	fix: 'See the log'
};

function reply(checks: Check[]) {
	return new Response(JSON.stringify({ ok: checks.every((c) => c.ok), checks }), { status: 200 });
}

afterEach(() => {
	vi.useRealTimers();
	vi.unstubAllGlobals();
});

test('recording stays off while the model downloads, with the failing check shown', async () => {
	vi.useFakeTimers();
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => reply([ffmpeg, installed, loginOk, modelDownloading, dataDir]))
	);
	render(Page);
	expect(await screen.findByText('downloading 42%')).toBeInTheDocument();
	expect(screen.getByRole('button', { name: 'Start recording' })).toBeDisabled();
	expect(screen.queryByRole('link', { name: 'Start recording' })).toBeNull();
});

test('a failing claude login warns but still lets you record', async () => {
	vi.useFakeTimers();
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => reply([ffmpeg, installed, loginFailing, modelReady, dataDir]))
	);
	render(Page);
	const start = await screen.findByRole('link', { name: 'Start recording' });
	expect(start).toHaveAttribute('href', '/record');
	expect(screen.getByText('not logged in')).toBeInTheDocument();
	expect(screen.getByText(/review waits/)).toBeInTheDocument();
});

test('when every check passes there is no health panel, only Start recording', async () => {
	vi.useFakeTimers();
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => reply([ffmpeg, installed, loginOk, modelReady, dataDir]))
	);
	render(Page);
	expect(await screen.findByRole('link', { name: 'Start recording' })).toBeInTheDocument();
	expect(screen.queryByRole('region', { name: 'Health' })).toBeNull();
	expect(screen.queryByText(/review waits/)).toBeNull();
});

test('Re-check asks for a deep check', async () => {
	vi.useFakeTimers();
	const fetch = vi.fn(async (_url: string) =>
		reply([ffmpeg, installed, loginOk, modelDownloading, dataDir])
	);
	vi.stubGlobal('fetch', fetch);
	render(Page);
	await screen.findByText('downloading 42%');
	await fireEvent.click(screen.getByRole('button', { name: 'Re-check' }));
	expect(fetch.mock.calls.map((c) => c[0])).toEqual(['/api/health?deep=1', '/api/health?deep=1']);
});

test('Try loading again asks the server to load the model', async () => {
	vi.useFakeTimers();
	const fetch = vi.fn(async (url: string) =>
		url === '/api/model/load'
			? new Response(JSON.stringify({ state: 'loading' }), { status: 202 })
			: reply([ffmpeg, installed, loginOk, modelError, dataDir])
	);
	vi.stubGlobal('fetch', fetch);
	render(Page);
	await fireEvent.click(await screen.findByRole('button', { name: 'Try loading again' }));
	await vi.advanceTimersByTimeAsync(0);
	expect(fetch.mock.calls.map((c) => c[0])).toContain('/api/model/load');
});

test('a server error shows its code; a network failure says so plainly', async () => {
	vi.useFakeTimers();
	let network = false;
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => {
			if (network) throw new TypeError('Failed to fetch');
			return new Response(JSON.stringify({ error: 'internal' }), { status: 500 });
		})
	);
	render(Page);
	expect(await screen.findByText(/internal/)).toBeInTheDocument();
	expect(screen.queryByText(/Could not reach the server/)).toBeNull();
	network = true;
	await vi.advanceTimersByTimeAsync(3000);
	expect(screen.getByText(/Could not reach the server/)).toBeInTheDocument();
});
