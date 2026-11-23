import { afterEach, expect, test, vi } from 'vitest';
import {
	ApiError,
	getHealth,
	keepLoginCheck,
	listSessions,
	request,
	uploadSession,
	type HealthReport
} from '#lib/api.ts';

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

/** Stubs the global fetch with one canned response and returns the mock. */
function stubFetch(res: Response) {
	const fetch = vi.fn().mockResolvedValue(res);
	vi.stubGlobal('fetch', fetch);
	return fetch;
}

/** The init (second argument) of the mock's only call. */
function initOf(fetch: ReturnType<typeof vi.fn>): RequestInit {
	expect(fetch).toHaveBeenCalledOnce();
	return fetch.mock.calls[0][1] as RequestInit;
}

afterEach(() => {
	vi.unstubAllGlobals();
	vi.restoreAllMocks();
});

test('getHealth throws ApiError on non-2xx', async () => {
	stubFetch(new Response('boom', { status: 500 }));
	await expect(getHealth()).rejects.toMatchObject({ status: 500 });
});

test('getHealth rejects with an ApiError carrying the backend error code', async () => {
	stubFetch(json({ error: 'bad_host' }, 403));
	const err = await getHealth().catch((e: unknown) => e);
	expect(err).toBeInstanceOf(ApiError);
	expect(err).toBeInstanceOf(Error);
	expect(err).toMatchObject({ status: 403, code: 'bad_host', message: 'bad_host' });
});

test('getHealth fetches /api/health and returns the report', async () => {
	const fetch = stubFetch(json(report));
	await expect(getHealth()).resolves.toEqual(report);
	expect(fetch).toHaveBeenCalledWith('/api/health', expect.anything());
});

test('getHealth(true) asks for the deep check with deep=1', async () => {
	const fetch = stubFetch(json(report));
	await getHealth(true);
	expect(fetch).toHaveBeenCalledWith('/api/health?deep=1', expect.anything());
});

test('request keeps Accept when init.headers given', async () => {
	const fetch = stubFetch(json({ ok: true }));
	await request('/api/settings', {
		method: 'PUT',
		headers: { 'Content-Type': 'application/json' },
		body: '{}'
	});
	const init = initOf(fetch);
	const headers = new Headers(init.headers);
	expect(headers.get('Accept')).toBe('application/json');
	expect(headers.get('Content-Type')).toBe('application/json');
	expect(init.method).toBe('PUT');
});

test('204 resolves undefined', async () => {
	stubFetch(new Response(null, { status: 204 }));
	await expect(request('/api/anything')).resolves.toBeUndefined();
});

test('ApiError carries field from {"error","field"}', async () => {
	stubFetch(json({ error: 'invalid_setting', field: 'max_record_seconds' }, 400));
	const err = await request('/api/settings').catch((e: unknown) => e);
	expect(err).toBeInstanceOf(ApiError);
	expect(err).toMatchObject({
		status: 400,
		code: 'invalid_setting',
		field: 'max_record_seconds'
	});
});

test('uploadSession sends content_type and an extension filename for audio/mp4;codecs=…', async () => {
	const fetch = stubFetch(json({ id: 7 }, 201));
	const type = 'audio/mp4;codecs=mp4a.40.2';
	const blob = new Blob([new Uint8Array([0, 0, 0, 24])], { type });
	await expect(uploadSession(blob, { topicId: 't0412' })).resolves.toEqual({ id: 7 });

	expect(fetch.mock.calls[0][0]).toBe('/api/sessions');
	const init = initOf(fetch);
	expect(init.method).toBe('POST');
	const form = init.body as FormData;
	expect(form).toBeInstanceOf(FormData);
	expect(form.get('content_type')).toBe(type);
	expect(form.get('topic_id')).toBe('t0412');
	expect(form.has('parent_session_id')).toBe(false);
	expect((form.get('audio') as File).name).toBe('recording.mp4');
});

test('uploadSession with empty blob.type names recording.webm', async () => {
	const fetch = stubFetch(json({ id: 8 }, 201));
	await uploadSession(new Blob([new Uint8Array([1, 2, 3])]), { parentId: 7 });

	const form = initOf(fetch).body as FormData;
	expect((form.get('audio') as File).name).toBe('recording.webm');
	expect(form.get('content_type')).toBe('');
	expect(form.get('parent_session_id')).toBe('7');
	expect(form.has('topic_id')).toBe(false);
});

test('listSessions serialises only set query params', async () => {
	const list = { items: [], total: 0, page: 2, per_page: 10 };
	const fetch = vi.fn().mockResolvedValueOnce(json(list)).mockResolvedValueOnce(json(list));
	vi.stubGlobal('fetch', fetch);
	await expect(
		listSessions({ from: '2026-11-01', format: undefined, sort: 'wpm', page: 2, per_page: 10 })
	).resolves.toEqual(list);
	const url = new URL(fetch.mock.calls[0][0] as string, 'http://x');
	expect(url.pathname).toBe('/api/sessions');
	expect([...url.searchParams]).toEqual([
		['from', '2026-11-01'],
		['sort', 'wpm'],
		['page', '2'],
		['per_page', '10']
	]);

	await listSessions({});
	expect(fetch.mock.calls[1][0]).toBe('/api/sessions');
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
