// Typed client for the Diction Diary backend (/api). Plan 2 adds the remaining endpoints.

/** One dependency check from GET /api/health (backend: diction_diary.health.HealthCheck). */
export type HealthCheck = {
	/** ffmpeg, claude_installed, claude_login (deep only), transcriber_model or data_dir. */
	name: string;
	ok: boolean;
	/** What was found, e.g. a path, "ready" or "downloading 42%". Shown as given. */
	detail: string;
	/** A plain-English fix; null when the check passes. Shown as given. */
	fix: string | null;
};

export type HealthReport = {
	ok: boolean;
	checks: HealthCheck[];
};

/** A non-2xx response. `message` is the backend's error code (`{"error": code}`) when it sent one. */
export class ApiError extends Error {
	readonly status: number;

	constructor(status: number, message: string) {
		super(message);
		this.name = 'ApiError';
		this.status = status;
	}
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
	const res = await fetch(path, { headers: { Accept: 'application/json' }, ...init });
	if (!res.ok) {
		throw new ApiError(res.status, await errorMessage(res));
	}
	return (await res.json()) as T;
}

async function errorMessage(res: Response): Promise<string> {
	const text = await res.text().catch(() => '');
	try {
		const body: unknown = JSON.parse(text);
		if (body && typeof body === 'object' && 'error' in body && typeof body.error === 'string') {
			return body.error;
		}
	} catch {
		// not JSON: fall through to the raw text
	}
	return text || res.statusText || `HTTP ${res.status}`;
}

/** The dependency report. `deep` adds the cached `claude_login` check. */
export function getHealth(deep = false): Promise<HealthReport> {
	return request<HealthReport>(deep ? '/api/health?deep=1' : '/api/health');
}

const LOGIN = 'claude_login';

/**
 * `next` with the `claude_login` check from an earlier deep report, when `next`
 * is shallow and lacks it. Lets the page poll cheaply (a deep check can start a
 * real `claude -p` probe) without dropping a failing login from view.
 */
export function keepLoginCheck(prev: HealthReport | null, next: HealthReport): HealthReport {
	const login = prev?.checks.find((c) => c.name === LOGIN);
	if (!login || next.checks.some((c) => c.name === LOGIN)) {
		return next;
	}
	const installed = next.checks.findIndex((c) => c.name === 'claude_installed');
	const at =
		installed >= 0 ? installed + 1 : Math.min(prev!.checks.indexOf(login), next.checks.length);
	const checks = [...next.checks.slice(0, at), login, ...next.checks.slice(at)];
	return { ok: checks.every((c) => c.ok), checks };
}
