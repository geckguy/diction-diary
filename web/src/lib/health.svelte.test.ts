import { flushSync } from 'svelte';
import { afterEach, expect, test, vi } from 'vitest';
import { createHealth, NETWORK_ERROR } from './health.svelte.ts';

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
const loginChecking: Check = {
	name: 'claude_login',
	ok: false,
	detail: 'checking whether claude is logged in',
	fix: 'Re-check in a moment.'
};
const model = (detail: string, ok: boolean): Check => ({
	name: 'transcriber_model',
	ok,
	detail,
	fix: ok ? null : 'Wait'
});
const modelReady = model('ready', true);
const modelDownloading = model('downloading 42%', false);
const modelError = model('error: out of memory', false);

function reply(checks: Check[]) {
	return new Response(JSON.stringify({ ok: checks.every((c) => c.ok), checks }), { status: 200 });
}

function json(status: number, body: unknown) {
	return new Response(JSON.stringify(body), { status });
}

/** A health store inside an effect root, as a component would hold it. */
async function start(opts?: { pollMs?: number }) {
	let h!: ReturnType<typeof createHealth>;
	const destroy = $effect.root(() => {
		h = createHealth(opts);
	});
	flushSync();
	await vi.advanceTimersByTimeAsync(0);
	return { h, destroy };
}

const urls = (fetch: ReturnType<typeof vi.fn>) => fetch.mock.calls.map((c) => c[0]);

afterEach(() => {
	vi.useRealTimers();
	vi.unstubAllGlobals();
});

test('canRecord false while model downloading, true when ready though claude_login fails', async () => {
	vi.useFakeTimers();
	let ready = false;
	vi.stubGlobal(
		'fetch',
		vi.fn(async () =>
			reply([ffmpeg, installed, loginFailing, ready ? modelReady : modelDownloading, dataDir])
		)
	);
	const { h, destroy } = await start();
	expect(h.report).not.toBeNull();
	expect(h.canRecord).toBe(false);
	expect(h.modelState).toBe('downloading');
	ready = true;
	await vi.advanceTimersByTimeAsync(3000);
	expect(h.modelState).toBe('ready');
	expect(h.canRecord).toBe(true);
	destroy();
});

test('canRecord is false before the first answer and while a required check is missing', async () => {
	vi.useFakeTimers();
	vi.stubGlobal(
		'fetch',
		vi.fn(() => new Promise<Response>(() => {}))
	);
	const { h, destroy } = await start();
	expect(h.report).toBeNull();
	expect(h.canRecord).toBe(false);
	expect(h.modelState).toBeNull();
	destroy();
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => reply([ffmpeg, modelReady]))
	);
	const second = await start();
	expect(second.h.canRecord).toBe(false); // no data_dir check
	second.destroy();
});

test('coachWarning when claude_login fails', async () => {
	vi.useFakeTimers();
	let login = loginFailing;
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => reply([ffmpeg, installed, login, modelReady, dataDir]))
	);
	const { h, destroy } = await start();
	expect(h.coachWarning).toBe(true);
	expect(h.canRecord).toBe(true);
	login = loginOk;
	await vi.advanceTimersByTimeAsync(3000);
	expect(h.coachWarning).toBe(false);
	destroy();
});

test('no coachWarning while the login check is still checking; it stays deep until done', async () => {
	vi.useFakeTimers();
	let login = loginChecking;
	const fetch = vi.fn(async () => reply([ffmpeg, installed, login, modelReady, dataDir]));
	vi.stubGlobal('fetch', fetch);
	const { h, destroy } = await start();
	expect(h.coachWarning).toBe(false);
	expect(h.canRecord).toBe(true);
	await vi.advanceTimersByTimeAsync(3000);
	expect(h.coachWarning).toBe(false);
	login = loginFailing;
	await vi.advanceTimersByTimeAsync(3000);
	expect(h.coachWarning).toBe(true);
	expect(urls(fetch).every((u) => u === '/api/health?deep=1')).toBe(true);
	destroy();
});

test('a missing claude warns even while the login check is checking', async () => {
	vi.useFakeTimers();
	const missing: Check = { name: 'claude_installed', ok: false, detail: 'not found', fix: 'x' };
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => reply([ffmpeg, missing, loginChecking, modelReady, dataDir]))
	);
	const { h, destroy } = await start();
	expect(h.coachWarning).toBe(true);
	destroy();
});

test('coachWarning when claude is not installed', async () => {
	vi.useFakeTimers();
	const missing: Check = { name: 'claude_installed', ok: false, detail: 'not found', fix: 'x' };
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => reply([ffmpeg, missing, modelReady, dataDir]))
	);
	const { h, destroy } = await start();
	expect(h.coachWarning).toBe(true);
	destroy();
});

test('ApiError shows its code, network failure shows "Could not reach the server"', async () => {
	vi.useFakeTimers();
	let fail: 'api' | 'network' = 'api';
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => {
			if (fail === 'api') return json(500, { error: 'internal' });
			throw new TypeError('Failed to fetch');
		})
	);
	const { h, destroy } = await start();
	expect(h.error).toBe('internal');
	fail = 'network';
	await vi.advanceTimersByTimeAsync(3000);
	expect(h.error).toBe(NETWORK_ERROR);
	expect(NETWORK_ERROR).toBe('Could not reach the server');
	destroy();
});

test('stops polling on unmount', async () => {
	vi.useFakeTimers();
	const fetch = vi.fn(async () => reply([ffmpeg, modelDownloading, dataDir]));
	vi.stubGlobal('fetch', fetch);
	const { destroy } = await start();
	await vi.advanceTimersByTimeAsync(3000);
	const before = fetch.mock.calls.length;
	expect(before).toBe(2);
	destroy();
	await vi.advanceTimersByTimeAsync(3000 * 5);
	expect(fetch).toHaveBeenCalledTimes(before);
});

test('an answer that lands after unmount does not restart polling', async () => {
	vi.useFakeTimers();
	const pending: ((r: Response) => void)[] = [];
	const fetch = vi.fn(() => new Promise<Response>((resolve) => pending.push(resolve)));
	vi.stubGlobal('fetch', fetch);
	const { destroy } = await start();
	destroy();
	pending[0](reply([ffmpeg, modelDownloading, dataDir]));
	await vi.advanceTimersByTimeAsync(3000 * 3);
	expect(fetch).toHaveBeenCalledTimes(1);
});

test('the store asks for the deep check once, then polls shallow while failing', async () => {
	vi.useFakeTimers();
	const fetch = vi.fn(async () => reply([modelDownloading]));
	vi.stubGlobal('fetch', fetch);
	const { h, destroy } = await start();
	expect(h.report?.checks[0].detail).toBe('downloading 42%');
	await vi.advanceTimersByTimeAsync(3000 * 3);
	expect(urls(fetch)).toEqual(['/api/health?deep=1', '/api/health', '/api/health', '/api/health']);
	destroy();
});

test('pollMs sets the poll interval', async () => {
	vi.useFakeTimers();
	const fetch = vi.fn(async () => reply([modelDownloading]));
	vi.stubGlobal('fetch', fetch);
	const { destroy } = await start({ pollMs: 500 });
	await vi.advanceTimersByTimeAsync(500 * 2);
	expect(fetch).toHaveBeenCalledTimes(3);
	destroy();
});

test('a pending login keeps polling deep until it settles, then polling stops', async () => {
	vi.useFakeTimers();
	const deepReplies = [
		[ffmpeg, loginChecking],
		[ffmpeg, loginOk]
	];
	const fetch = vi.fn(async (url: string) =>
		url.endsWith('deep=1') ? reply(deepReplies.shift() ?? [ffmpeg, loginOk]) : reply([ffmpeg])
	);
	vi.stubGlobal('fetch', fetch);
	const { h, destroy } = await start();
	expect(h.report?.checks.find((c) => c.name === 'claude_login')?.ok).toBe(false);
	await vi.advanceTimersByTimeAsync(3000);
	expect(h.report?.checks.find((c) => c.name === 'claude_login')?.ok).toBe(true);
	await vi.advanceTimersByTimeAsync(3000 * 5);
	expect(urls(fetch)).toEqual(['/api/health?deep=1', '/api/health?deep=1']);
	destroy();
});

test('a shallow poll keeps the failing login check from the last deep report', async () => {
	vi.useFakeTimers();
	vi.stubGlobal(
		'fetch',
		vi.fn(async (url: string) =>
			url.endsWith('deep=1')
				? reply([ffmpeg, installed, loginFailing, modelDownloading])
				: reply([ffmpeg, installed, modelDownloading])
		)
	);
	const { h, destroy } = await start();
	await vi.advanceTimersByTimeAsync(3000);
	expect(h.report?.checks.map((c) => c.name)).toContain('claude_login');
	expect(h.coachWarning).toBe(true);
	destroy();
});

test('recheck after polling stopped resumes polling when it finds a failure', async () => {
	vi.useFakeTimers();
	let broken = false;
	const fetch = vi.fn(async () =>
		reply(broken ? [ffmpeg, loginOk, modelDownloading] : [ffmpeg, loginOk])
	);
	vi.stubGlobal('fetch', fetch);
	const { h, destroy } = await start();
	await vi.advanceTimersByTimeAsync(3000 * 3);
	expect(fetch).toHaveBeenCalledTimes(1);
	broken = true;
	await h.recheck();
	expect(h.modelState).toBe('downloading');
	await vi.advanceTimersByTimeAsync(3000 * 2);
	expect(fetch).toHaveBeenCalledTimes(4);
	destroy();
});

test('an older in-flight poll cannot overwrite a newer recheck result', async () => {
	vi.useFakeTimers();
	const pending: ((r: Response) => void)[] = [];
	vi.stubGlobal(
		'fetch',
		vi.fn(() => new Promise<Response>((resolve) => pending.push(resolve)))
	);
	const { h, destroy } = await start();
	void h.recheck();
	expect(pending).toHaveLength(2);
	pending[1](reply([ffmpeg, loginOk])); // the newer recheck answers first
	await vi.advanceTimersByTimeAsync(0);
	pending[0](reply([ffmpeg, loginOk, modelDownloading])); // then the stale first load
	await vi.advanceTimersByTimeAsync(0);
	expect(h.report?.ok).toBe(true);
	destroy();
});

test('retryModel posts a model load, then re-checks health', async () => {
	vi.useFakeTimers();
	let loading = false;
	const fetch = vi.fn(async (url: string, init?: RequestInit) => {
		if (url === '/api/model/load' && init?.method === 'POST') {
			loading = true;
			return json(202, { state: 'loading' });
		}
		return reply([ffmpeg, loading ? model('loading', true) : modelError, dataDir]);
	});
	vi.stubGlobal('fetch', fetch);
	const { h, destroy } = await start();
	expect(h.modelState).toBe('error');
	await h.retryModel();
	expect(urls(fetch)).toContain('/api/model/load');
	expect(h.modelState).toBe('loading');
	expect(h.error).toBeNull();
	destroy();
});

test.each([
	[409, { error: 'not_needed' }],
	[404, { error: 'not_found' }]
])('retryModel on a %i just re-checks health', async (status, body) => {
	vi.useFakeTimers();
	const fetch = vi.fn(async (url: string) =>
		url === '/api/model/load' ? json(status, body) : reply([ffmpeg, modelError, dataDir])
	);
	vi.stubGlobal('fetch', fetch);
	const { h, destroy } = await start();
	const before = fetch.mock.calls.length;
	await h.retryModel();
	expect(h.error).toBeNull();
	expect(h.report).not.toBeNull();
	expect(urls(fetch).slice(before)).toEqual(['/api/model/load', '/api/health']);
	destroy();
});

test('retryModel keeps an unexpected server error apart from the health error', async () => {
	vi.useFakeTimers();
	let fails = true;
	vi.stubGlobal(
		'fetch',
		vi.fn(async (url: string) =>
			url === '/api/model/load'
				? fails
					? json(500, { error: 'internal' })
					: json(202, { state: 'loading' })
				: reply([ffmpeg, modelError, dataDir])
		)
	);
	const { h, destroy } = await start();
	expect(h.modelRetryError).toBeNull();
	await h.retryModel();
	expect(h.modelRetryError).toBe('internal');
	expect(h.error).toBeNull();
	fails = false;
	await h.retryModel();
	expect(h.modelRetryError).toBeNull();
	destroy();
});

test('a failed retry message clears once the model state moves on', async () => {
	vi.useFakeTimers();
	let current = modelError;
	vi.stubGlobal(
		'fetch',
		vi.fn(async (url: string) =>
			url === '/api/model/load'
				? json(500, { error: 'internal' })
				: reply([ffmpeg, current, dataDir])
		)
	);
	const { h, destroy } = await start();
	await h.retryModel();
	expect(h.modelRetryError).toBe('internal');
	// The model recovers by itself, loads, then fails again: the old message is stale.
	current = model('loading', false);
	await vi.advanceTimersByTimeAsync(3000);
	expect(h.modelState).toBe('loading');
	expect(h.modelRetryError).toBeNull();
	current = modelError;
	await vi.advanceTimersByTimeAsync(3000);
	expect(h.modelState).toBe('error');
	expect(h.modelRetryError).toBeNull();
	destroy();
});
