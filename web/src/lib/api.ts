// Typed client for the Diction Diary backend (/api).
//
// The types mirror the JSON the backend sends: dataclasses become objects,
// dates and datetimes become ISO strings, enums become their values
// (diction_diary.api.serialize.to_json).

// Health and the speech model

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

/** 202 from POST /api/model/load. When no load is needed it is a 409 `not_needed` instead. */
export type ModelLoadResult = { state: 'loading' };

// Topics and today

export type Topic = {
	id: string;
	prompt: string;
	domain: string;
	format: string;
	familiarity: 'known' | 'new';
	/** Set for `new` topics only. */
	primer: string | null;
};

export type Focus = {
	title: string;
	instruction: string;
	/** The date of the review that set this focus. */
	from_date: string;
};

export type Streak = {
	current: number;
	longest: number;
};

export type SessionStatus =
	'recorded' | 'transcribing' | 'analysing' | 'done' | 'coach_pending' | 'failed';

/** A session row (backend: diction_diary.models.Session). */
export type Session = {
	id: number;
	date: string;
	topic_id: string;
	attempt: number;
	parent_session_id: number | null;
	audio_path: string;
	duration_s: number | null;
	status: SessionStatus;
	error: string | null;
	transcriber: string | null;
	provider: string | null;
	model: string | null;
	created_at: string;
};

export type TodayView = {
	date: string;
	topic: Topic;
	last_focus: Focus | null;
	streak: Streak;
	/** The diary's day number: days with a finished session before today, plus one. */
	entry: number;
	sessions_today: Session[];
};

// Sessions

export type Word = {
	index: number;
	text: string;
	start: number;
	end: number;
	confidence: number | null;
};

export type Transcript = {
	text: string;
	words: Word[];
	language: string;
};

/** A flagged span of words. `start_idx`/`end_idx` are Word.index values; `end_idx` is inclusive. */
export type Finding = {
	/** filler, hedge, repetition, restart, overused, starter or other. A string because the
	 * coach may invent a kind; the frontend maps unknown kinds to `'other'`. */
	kind: string;
	term: string;
	start_idx: number;
	end_idx: number;
	source: 'python' | 'llm';
	confidence: 'high' | 'candidate' | null;
	/** null: not reviewed by the coach (yet). */
	verdict: 'confirmed' | 'rejected' | 'added' | null;
	note: string | null;
	id: number | null;
};

export type SessionDetail = {
	id: number;
	date: string;
	attempt: number;
	parent_session_id: number | null;
	status: SessionStatus;
	/** e.g. `no_speech`, `transcription` or `internal`. */
	error: string | null;
	duration_s: number | null;
	/** null when the topic has left the bank. */
	topic: Topic | null;
	transcript: Transcript | null;
	findings: Finding[];
	metrics: { python: Record<string, number>; llm: Record<string, number> };
	review: ReviewResponse | null;
};

export type SessionListItem = {
	id: number;
	date: string;
	attempt: number;
	parent_session_id: number | null;
	status: SessionStatus;
	duration_s: number | null;
	/** null when the topic has left the bank. */
	topic: Pick<Topic, 'id' | 'prompt' | 'format' | 'domain'> | null;
	wpm: number | null;
	/** `llm_fillers_confirmed_per_min`, or null when there is none. */
	fillers_per_min: number | null;
	/** The mean of the rubric scores present, or null. */
	rubric_mean: number | null;
};

export type SessionList = {
	items: SessionListItem[];
	total: number;
	page: number;
	per_page: number;
};

/** Query parameters for GET /api/sessions; every one is optional. */
export type SessionQuery = {
	/** YYYY-MM-DD, inclusive. */
	from?: string;
	/** YYYY-MM-DD, inclusive. */
	to?: string;
	format?: string;
	domain?: string;
	status?: SessionStatus;
	/** Default `date`. */
	sort?: 'date' | 'duration' | 'wpm' | 'fillers' | 'score';
	/** Default `desc`. */
	order?: 'asc' | 'desc';
	/** 1-based, default 1. */
	page?: number;
	/** 1–100, default 25. */
	per_page?: number;
};

// The coach's review (backend: diction_diary.coach.schema.ReviewResponse)

export type ReviewResponse = {
	finding_verdicts: {
		finding_id: number;
		verdict: 'confirmed' | 'rejected';
		note: string | null;
	}[];
	added_findings: {
		kind: string;
		term: string;
		start_idx: number;
		end_idx: number;
		note: string;
	}[];
	gist: string;
	/** Two or three. `start_idx`/`end_idx` are null when the issue has no span. */
	issues: {
		title: string;
		quote: string;
		start_idx: number | null;
		end_idx: number | null;
		why: string;
		better_version: string;
	}[];
	/** One or two. */
	strengths: { title: string; quote: string | null; note: string }[];
	progress: string;
	focus_followed: 'yes' | 'partly' | 'no' | 'n/a';
	focus_next: { title: string; instruction: string };
	suggestions: { original: string; suggested: string }[];
	/** Each score is 1–5. */
	rubric: {
		clarity: number;
		structure: number;
		concision: number;
		vocabulary: number;
		confidence: number;
		fluency: number;
	};
	notebook: string;
};

// Notebook

export type Notebook = {
	/** The latest version's text, or null before the first review. */
	content: string | null;
	/** Oldest first. */
	versions: { id: number; session_id: number | null; created_at: string }[];
};

export type NotebookVersion = {
	id: number;
	session_id: number | null;
	created_at: string;
	content: string;
};

// Settings

export type Settings = {
	model: string;
	effort: string;
	/** 0 hides Prep. */
	prep_seconds: number;
	min_record_seconds: number;
	target_record_seconds: number;
	max_record_seconds: number;
	short_warning_seconds: number;
};

export type SettingsResponse = {
	settings: Settings;
	/** Read-only here: set in config.toml, applied on restart. */
	fixed: { provider: string; transcriber: string };
	choices: { model: string[]; effort: string[] };
};

// Stats

export type StatsRange = '2w' | '3m' | 'all';

type Rubric = ReviewResponse['rubric'];

export type Stats = {
	range: StatsRange;
	today: string;
	overview: {
		/** All-time streaks. */
		current_streak: number;
		longest_streak: number;
		/** In range. */
		total_sessions: number;
		total_minutes: number;
		/** Only the days that have a done session. */
		calendar: { date: string; count: number }[];
	};
	trends: {
		/** Keyed by metric name, e.g. `wpm`, `mtld`, `rubric_clarity`. Points in session order.
		 * Every trend metric has a key, with an empty list when it has no points. */
		series: Record<
			string,
			{ session_id: number; date: string; value: number; mean7: number }[] | undefined
		>;
		/** Present for a metric only when it has at least 6 points. */
		change: Record<string, { first: number; last: number; n: number } | undefined>;
	};
	fillers: {
		terms: {
			term: string;
			kind: string;
			/** One point per session in range. `per_min` is null when the session has no
			 * speaking time to divide by. */
			points: { session_id: number; date: string; count: number; per_min: number | null }[];
		}[];
		/** Both empty with fewer than 10 sessions in range. */
		retired: { term: string; kind: string; before: number; after: number }[];
		rising: { term: string; kind: string; before: number; after: number }[];
	};
	vocabulary: {
		first_time_words: { word: string; date: string; session_id: number }[];
		overused: { term: string; sessions: number }[];
		suggestions: {
			original: string;
			suggested: string;
			suggested_on: string;
			adopted_count: number;
			first_adopted_on: string | null;
		}[];
	};
	focus: {
		items: {
			date: string;
			session_id: number;
			title: string;
			instruction: string;
			/** How the next review judged it; null until there is one. */
			verdict: 'yes' | 'partly' | 'no' | 'n/a' | null;
		}[];
		rate: number | null;
	};
	by_format: { key: string; sessions: number; rubric: Partial<Rubric> }[];
	by_domain: { key: string; sessions: number; rubric: Partial<Rubric> }[];
	retry_uplift: { pairs: number; mean_delta: number | null };
};

// Transport

/** A non-2xx response. `code` (also the `message`) is the backend's `{"error": code}`,
 * or the raw body when it sent none; `field` names the offending field when it sent one. */
export class ApiError extends Error {
	readonly status: number;
	readonly code: string;
	readonly field: string | undefined;

	constructor(status: number, code: string, field?: string) {
		super(code);
		this.name = 'ApiError';
		this.status = status;
		this.code = code;
		this.field = field;
	}
}

/** fetch with the default `Accept: application/json` merged under `init.headers`;
 * throws ApiError on a non-2xx response. */
async function send(path: string, init: RequestInit = {}): Promise<Response> {
	const headers = new Headers(init.headers);
	if (!headers.has('Accept')) {
		headers.set('Accept', 'application/json');
	}
	const res = await fetch(path, { ...init, headers });
	if (!res.ok) {
		throw await apiError(res);
	}
	return res;
}

/** The parsed JSON body, or undefined for a 204. */
export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
	const res = await send(path, init);
	if (res.status === 204) {
		return undefined as T;
	}
	return (await res.json()) as T;
}

async function apiError(res: Response): Promise<ApiError> {
	const text = await res.text().catch(() => '');
	try {
		const body: unknown = JSON.parse(text);
		if (body && typeof body === 'object' && 'error' in body && typeof body.error === 'string') {
			const field = 'field' in body && typeof body.field === 'string' ? body.field : undefined;
			return new ApiError(res.status, body.error, field);
		}
	} catch {
		// not JSON: fall through to the raw text
	}
	return new ApiError(res.status, text || res.statusText || `HTTP ${res.status}`);
}

function sendJson<T>(path: string, method: 'POST' | 'PUT', body?: unknown): Promise<T> {
	if (body === undefined) {
		return request<T>(path, { method });
	}
	return request<T>(path, {
		method,
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body)
	});
}

// Endpoints

/** The dependency report. `deep` adds the cached `claude_login` check. */
export function getHealth(deep = false): Promise<HealthReport> {
	return request<HealthReport>(deep ? '/api/health?deep=1' : '/api/health');
}

/** Restarts a failed or missing model load. 409 `not_needed` otherwise. */
export function loadModel(): Promise<ModelLoadResult> {
	return sendJson<ModelLoadResult>('/api/model/load', 'POST');
}

export function getToday(): Promise<TodayView> {
	return request<TodayView>('/api/today');
}

/** Skips today's topic and returns the view with a new one. */
export function skipToday(): Promise<TodayView> {
	return sendJson<TodayView>('/api/today/skip', 'POST');
}

/** The container a recording's media type names, ignoring parameters such as `;codecs=…`. */
export function extFor(type: string): 'webm' | 'mp4' | 'ogg' | 'wav' | null {
	const media = type.split(';', 1)[0].trim().toLowerCase();
	switch (media) {
		case 'audio/webm':
		case 'video/webm':
			return 'webm';
		case 'audio/mp4':
		case 'video/mp4':
		case 'audio/m4a':
		case 'audio/x-m4a':
			return 'mp4';
		case 'audio/ogg':
			return 'ogg';
		case 'audio/wav':
		case 'audio/wave':
		case 'audio/x-wav':
		case 'audio/vnd.wave':
			return 'wav';
		default:
			return null;
	}
}

/**
 * Uploads a recording as a new session: a first attempt at `topicId`, or a try
 * again of `parentId`. The backend sniffs the container from the bytes; the
 * `content_type` field and the filename are fallbacks, since multipart parts
 * lose their own type on the way in.
 */
export function uploadSession(
	blob: Blob,
	opts: { topicId?: string; parentId?: number }
): Promise<{ id: number }> {
	const form = new FormData();
	form.append('audio', blob, `recording.${extFor(blob.type) ?? 'webm'}`);
	form.append('content_type', blob.type);
	if (opts.topicId !== undefined) {
		form.append('topic_id', opts.topicId);
	}
	if (opts.parentId !== undefined) {
		form.append('parent_session_id', String(opts.parentId));
	}
	return request<{ id: number }>('/api/sessions', { method: 'POST', body: form });
}

export function getSession(id: number): Promise<SessionDetail> {
	return request<SessionDetail>(`/api/sessions/${id}`);
}

/** Restarts a `coach_pending` or `failed` session. 409 `cannot_retry` otherwise. */
export function retrySession(id: number): Promise<{ id: number; status: SessionStatus }> {
	return sendJson<{ id: number; status: SessionStatus }>(`/api/sessions/${id}/retry`, 'POST');
}

export async function getSessionAudio(id: number): Promise<Blob> {
	const res = await send(`/api/sessions/${id}/audio`);
	return res.blob();
}

/** GET /api/sessions with only the parameters that are set. */
export function listSessions(q: SessionQuery): Promise<SessionList> {
	const params = new URLSearchParams();
	for (const [key, value] of Object.entries(q)) {
		if (value !== undefined && value !== null && value !== '') {
			params.append(key, String(value));
		}
	}
	const qs = params.toString();
	return request<SessionList>(qs ? `/api/sessions?${qs}` : '/api/sessions');
}

export function getStats(range: StatsRange): Promise<Stats> {
	return request<Stats>(`/api/stats?range=${range}`);
}

export function getNotebook(): Promise<Notebook> {
	return request<Notebook>('/api/notebook');
}

export function getNotebookVersion(id: number): Promise<NotebookVersion> {
	return request<NotebookVersion>(`/api/notebook/versions/${id}`);
}

export function getSettings(): Promise<SettingsResponse> {
	return request<SettingsResponse>('/api/settings');
}

/** Saves any subset of the settings. A bad value is a 400 whose ApiError names the `field`. */
export function putSettings(patch: Partial<Settings>): Promise<SettingsResponse> {
	return sendJson<SettingsResponse>('/api/settings', 'PUT', patch);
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
