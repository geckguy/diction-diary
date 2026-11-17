import { afterEach, expect, test, vi } from 'vitest';
import { ApiError, getHealth, keepLoginCheck, type HealthReport } from './api';

const report: HealthReport = {
	ok: true,
	checks: [{ name: 'ffmpeg', ok: true, detail: '/opt/homebrew/bin/ffmpeg', fix: null }]
};

function json(body: unknown, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { 'Content-Type': 'application/json' }
	});
}

afterEach(() => {
	vi.restoreAllMocks();
});

test('getHealth throws ApiError on non-2xx', async () => {
	globalThis.fetch = vi.fn().mockResolvedValue(new Response('boom', { status: 500 }));
	await expect(getHealth()).rejects.toMatchObject({ status: 500 });
});

test('getHealth rejects with an ApiError carrying the backend error code', async () => {
	globalThis.fetch = vi.fn().mockResolvedValue(json({ error: 'bad_host' }, 403));
	const err = await getHealth().catch((e: unknown) => e);
	expect(err).toBeInstanceOf(ApiError);
	expect(err).toBeInstanceOf(Error);
	expect(err).toMatchObject({ status: 403, message: 'bad_host' });
});

test('getHealth fetches /api/health and returns the report', async () => {
	const fetch = vi.fn().mockResolvedValue(json(report));
	globalThis.fetch = fetch;
	await expect(getHealth()).resolves.toEqual(report);
	expect(fetch).toHaveBeenCalledWith('/api/health', expect.anything());
});

test('getHealth(true) asks for the deep check with deep=1', async () => {
	const fetch = vi.fn().mockResolvedValue(json(report));
	globalThis.fetch = fetch;
	await getHealth(true);
	expect(fetch).toHaveBeenCalledWith('/api/health?deep=1', expect.anything());
});

test('keepLoginCheck carries claude_login from a deep report into a shallow one', () => {
	const deep: HealthReport = {
		ok: false,
		checks: [
			{ name: 'ffmpeg', ok: true, detail: '/bin/ffmpeg', fix: null },
			{ name: 'claude_login', ok: false, detail: 'not logged in', fix: 'Run `claude`' },
			{ name: 'transcriber_model', ok: false, detail: 'downloading 10%', fix: 'Wait' }
		]
	};
	const shallow: HealthReport = {
		ok: true,
		checks: [
			{ name: 'ffmpeg', ok: true, detail: '/bin/ffmpeg', fix: null },
			{ name: 'transcriber_model', ok: true, detail: 'ready', fix: null }
		]
	};
	const merged = keepLoginCheck(deep, shallow);
	expect(merged.checks.map((c) => c.name)).toEqual(['ffmpeg', 'claude_login', 'transcriber_model']);
	expect(merged.ok).toBe(false);
	expect(keepLoginCheck(null, shallow)).toEqual(shallow);
	expect(keepLoginCheck(deep, deep)).toEqual(deep);
});
