import { fireEvent, render, screen, within } from '@testing-library/svelte';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { HealthCheck, Session, TodayView, Topic } from '#lib/api.ts';
import Page from './+page.svelte';

const goto = vi.hoisted(() => vi.fn());
vi.mock('$app/navigation', () => ({ goto }));

// The poll loop itself is pinned in #lib/health.svelte.test.ts; these check the screen.

const ok = (name: string, detail: string): HealthCheck => ({ name, ok: true, detail, fix: null });
const ffmpeg = ok('ffmpeg', '/bin/ffmpeg');
const installed = ok('claude_installed', '/bin/claude');
const dataDir = ok('data_dir', 'data');
const loginOk = ok('claude_login', 'logged in');
const modelReady = ok('transcriber_model', 'ready');
const loginFailing: HealthCheck = {
	name: 'claude_login',
	ok: false,
	detail: 'not logged in',
	fix: 'Run claude and log in.'
};
const modelDownloading: HealthCheck = {
	name: 'transcriber_model',
	ok: false,
	detail: 'downloading 42%',
	fix: 'Wait'
};
const modelError: HealthCheck = {
	name: 'transcriber_model',
	ok: false,
	detail: 'error: out of memory',
	fix: 'See the log'
};
const allGood = [ffmpeg, installed, loginOk, modelReady, dataDir];

const known: Topic = {
	id: 't-known',
	prompt: 'Is it ever right to break a promise?',
	domain: 'philosophy',
	format: 'opinion',
	familiarity: 'known',
	primer: null
};
const fresh: Topic = {
	id: 't-new',
	prompt: 'How does a sourdough starter work?',
	domain: 'nature_environment',
	format: 'explain',
	familiarity: 'new',
	primer: 'A starter is a culture of wild yeast and bacteria.'
};
const story: Topic = {
	id: 't-story',
	prompt: 'The best meal you ever cooked',
	domain: 'food',
	format: 'story',
	familiarity: 'known',
	primer: null
};

const session = (
	id: number,
	status: Session['status'],
	attempt = 1,
	parent: number | null = null,
	at = '09:14'
): Session => ({
	id,
	date: '2026-11-24',
	topic_id: 't-known',
	attempt,
	parent_session_id: parent,
	audio_path: `audio/${id}.webm`,
	duration_s: 95,
	status,
	error: null,
	transcriber: null,
	provider: null,
	model: null,
	created_at: `2026-11-24T${at}:00`
});

const view = (over: Partial<TodayView> = {}): TodayView => ({
	date: '2026-11-24',
	topic: known,
	last_focus: {
		title: 'Land the first sentence',
		instruction: 'Open with your claim, then give the reason.',
		from_date: '2026-11-23'
	},
	streak: { current: 6, longest: 11 },
	entry: 7,
	sessions_today: [],
	...over
});

type Server = {
	health: HealthCheck[];
	today: TodayView;
	skipped: TodayView;
	sessions: number;
	prep: number;
	modelLoad: () => Response;
	healthFails: null | 'internal' | 'network';
};

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

let server: Server;
let fetch: ReturnType<typeof vi.fn>;

/** Routes each request to the fake server's state. */
function stub(over: Partial<Server> = {}) {
	server = {
		health: allGood,
		today: view(),
		skipped: view({ topic: story }),
		sessions: 6,
		prep: 60,
		modelLoad: () => json({ state: 'loading' }, 202),
		healthFails: null,
		...over
	};
	fetch = vi.fn(async (url: string, init?: RequestInit) => {
		const path = url.split('?', 1)[0];
		if (path === '/api/health') {
			if (server.healthFails === 'network') throw new TypeError('Failed to fetch');
			if (server.healthFails === 'internal') return json({ error: 'internal' }, 500);
			return json({ ok: server.health.every((c) => c.ok), checks: server.health });
		}
		if (path === '/api/model/load') return server.modelLoad();
		if (path === '/api/today/skip' && init?.method === 'POST') {
			server.today = server.skipped;
			return json(server.today);
		}
		if (path === '/api/today') return json(server.today);
		if (path === '/api/sessions')
			return json({ items: [], total: server.sessions, page: 1, per_page: 1 });
		if (path === '/api/settings') {
			return json({
				settings: {
					model: 'sonnet',
					effort: 'medium',
					prep_seconds: server.prep,
					min_record_seconds: 30,
					target_record_seconds: 90,
					max_record_seconds: 180,
					short_warning_seconds: 20
				},
				fixed: { provider: 'claude_code', transcriber: 'parakeet' },
				choices: { model: ['sonnet'], effort: ['medium'] }
			});
		}
		return json({ error: 'not_found' }, 404);
	});
	vi.stubGlobal('fetch', fetch);
}

const urls = () => fetch.mock.calls.map((c) => c[0] as string);
const startSpeaking = () => screen.getByRole('link', { name: 'Start speaking' });
/** An element whose own text, across child nodes, is exactly `text`. */
const byText = (text: string) =>
	screen.getByText(
		(_, el) => el?.tagName === 'P' && el.textContent?.replace(/\s+/g, ' ').trim() === text
	);
const space = (target: Element = document.body) =>
	fireEvent.keyDown(target, { key: ' ', code: 'Space' });

beforeEach(() => {
	vi.useFakeTimers();
	goto.mockClear();
});

afterEach(() => {
	vi.useRealTimers();
	vi.unstubAllGlobals();
	document.body.innerHTML = '';
});

// The brief's seven

test('renders prompt, tags and primer for new topics', async () => {
	stub({ today: view({ topic: fresh }) });
	render(Page);
	expect(await screen.findByRole('heading', { level: 2, name: fresh.prompt })).toBeInTheDocument();
	expect(screen.getByText('An explanation, on nature and environment')).toBeInTheDocument();
	expect(screen.getByText('New to you')).toBeInTheDocument();
	expect(screen.getByText(fresh.primer!)).toBeInTheDocument();
	expect(screen.getByText('Tuesday 24 November')).toHaveAttribute('datetime', '2026-11-24');
});

test('a known topic has no primer and the article follows the format', async () => {
	stub({ today: view({ topic: story }) });
	render(Page);
	expect(await screen.findByText('A story, on food')).toBeInTheDocument();
	expect(screen.queryByText('New to you')).toBeNull();
});

test.each([
	['opinion', 'philosophy', 'An opinion, on philosophy'],
	['hypothetical', 'everyday_life', 'A hypothetical, on everyday life']
])('format %s on %s reads as a noun phrase', async (format, domain, line) => {
	stub({ today: view({ topic: { ...known, format, domain } }) });
	render(Page);
	expect(await screen.findByText(line)).toBeInTheDocument();
});

test('gate shows while the model downloads, with its percentage', async () => {
	stub({ health: [ffmpeg, installed, loginOk, modelDownloading, dataDir] });
	render(Page);
	expect(await screen.findByRole('heading', { name: 'Getting ready' })).toBeInTheDocument();
	expect(screen.getByText('Downloading the speech model: 42%')).toBeInTheDocument();
	expect(screen.getByRole('progressbar', { name: 'Speech model download' })).toHaveAttribute(
		'value',
		'42'
	);
	// The gate stands in for the topic and its actions.
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.queryByRole('heading', { name: known.prompt })).toBeNull();
	expect(screen.queryByRole('link', { name: 'Start speaking' })).toBeNull();
	expect(screen.queryByRole('button', { name: 'Start speaking' })).toBeNull();
});

test('gate gives way to the topic when checks pass', async () => {
	stub({ health: [ffmpeg, installed, loginOk, modelDownloading, dataDir] });
	render(Page);
	await screen.findByRole('heading', { name: 'Getting ready' });

	server.health = allGood;
	await vi.advanceTimersByTimeAsync(3000);
	expect(screen.getByRole('heading', { name: known.prompt })).toBeInTheDocument();
	expect(startSpeaking()).toHaveAttribute('href', '/record');
	expect(screen.getByRole('link', { name: 'Prep first (1:00)' })).toHaveAttribute(
		'href',
		'/record?prep=1'
	);
	expect(screen.queryByRole('heading', { name: 'Getting ready' })).toBeNull();
	expect(document.activeElement).toBe(document.body);
});

test('Prep hidden when prep_seconds is 0', async () => {
	stub({ prep: 0 });
	render(Page);
	expect(await screen.findByRole('link', { name: 'Start speaking' })).toBeInTheDocument();
	expect(screen.queryByRole('link', { name: /Prep/ })).toBeNull();
	expect(screen.queryByRole('button', { name: /Prep/ })).toBeNull();
});

test('Skip swaps topic', async () => {
	stub();
	render(Page);
	await screen.findByRole('heading', { level: 2, name: known.prompt });
	await fireEvent.click(screen.getByRole('button', { name: 'Skip this topic' }));
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByRole('heading', { level: 2, name: story.prompt })).toBeInTheDocument();
	expect(screen.getByText('A story, on food')).toBeInTheDocument();
	expect(fetch.mock.calls.some((c) => c[0] === '/api/today/skip' && c[1]?.method === 'POST')).toBe(
		true
	);
});

test('headings start at one level and skip none, with the health panel up', async () => {
	stub({ health: [ffmpeg, installed, loginOk, modelDownloading, dataDir] });
	render(Page);
	await screen.findByRole('heading', { name: 'Getting ready' });
	const levels = screen.getAllByRole('heading').map((h) => Number(h.tagName.slice(1)));
	expect(levels[0]).toBe(1);
	levels.forEach((l, i) => i > 0 && expect(l).toBeLessThanOrEqual(levels[i - 1] + 1));
});

test('while the topic loads there is still a level-one heading', async () => {
	stub();
	render(Page);
	expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument();
});

test('Space starts only when focus is not in a field', async () => {
	stub();
	render(Page);
	await screen.findByRole('link', { name: 'Start speaking' });

	for (const tag of ['input', 'textarea', 'select']) {
		const field = document.createElement(tag);
		document.body.append(field);
		field.focus();
		await space(field);
		field.remove();
	}
	const editable = document.createElement('div');
	editable.setAttribute('contenteditable', 'true'); // jsdom lacks the contentEditable property
	document.body.append(editable);
	await space(editable);
	editable.remove();
	// A focused button keeps Space for itself.
	await space(screen.getByRole('button', { name: 'Skip this topic' }));
	expect(goto).not.toHaveBeenCalled();

	await space();
	expect(goto).toHaveBeenCalledExactlyOnceWith('/record');
});

test('Space does nothing while recording is off', async () => {
	stub({ health: [ffmpeg, installed, loginOk, modelDownloading, dataDir] });
	render(Page);
	await screen.findByText('Downloading the speech model: 42%');
	await space();
	expect(goto).not.toHaveBeenCalled();
});

test("lists today's sessions with links", async () => {
	stub({
		today: view({
			sessions_today: [
				session(12, 'done', 1, null, '12:33'),
				session(13, 'coach_pending', 2, 12, '12:35'),
				session(14, 'done', 1, null, '12:37'),
				session(15, 'failed', 3, 13, '12:40')
			]
		})
	});
	render(Page);
	const list = await screen.findByRole('list', { name: 'Today’s sessions' });
	const links = within(list).getAllByRole('link');
	expect(links.map((a) => a.getAttribute('href'))).toEqual([
		'/sessions/12',
		'/sessions/13',
		'/sessions/15',
		'/sessions/14'
	]);
	expect(links.map((a) => a.textContent?.replace(/\s+/g, ' ').trim())).toEqual([
		'Take 1 12:33 Done',
		'Retry 12:35 Review pending',
		'Retry 2 12:40 !Failed',
		'Take 2 12:37 Done'
	]);
	// Retries sit in a list nested under their first take.
	const first = links[0].closest('li')!;
	const retries = within(first).getByRole('list');
	expect(
		within(retries)
			.getAllByRole('link')
			.map((a) => a.getAttribute('href'))
	).toEqual(['/sessions/13', '/sessions/15']);
	expect(screen.queryByText(/Attempt/)).toBeNull();
	expect(screen.getByText('Yesterday’s focus')).toBeInTheDocument();
	expect(screen.getByText('Land the first sentence')).toBeInTheDocument();
	expect(byText('6 days running')).toBeInTheDocument();
	expect(byText('best 11')).toBeInTheDocument();
});

test('the dateline shows the entry; a retry of another day heads its take', async () => {
	stub({
		today: view({
			sessions_today: [session(20, 'done', 2, 9, '10:00'), session(21, 'done', 3, 20, '10:05')]
		}),
		sessions: 2
	});
	render(Page);
	const list = await screen.findByRole('list', { name: 'Today’s sessions' });
	expect(screen.getByText('Entry 7')).toBeInTheDocument();
	expect(
		within(list)
			.getAllByRole('link')
			.map((a) => a.textContent?.replace(/\s+/g, ' ').trim())
	).toEqual(['Take 1 · Retry 10:00 Done', 'Retry 2 10:05 Done']);
	expect(urls()).not.toContain('/api/sessions?status=done&per_page=1');
});

test('first-day empty state: no focus note, streak 0 copy', async () => {
	stub({
		today: view({ last_focus: null, streak: { current: 0, longest: 0 }, entry: 1 }),
		sessions: 0
	});
	render(Page);
	expect(await screen.findByText('Entry 1')).toBeInTheDocument();
	expect(screen.queryByText('Yesterday’s focus')).toBeNull();
	expect(byText('No streak yet.')).toBeInTheDocument();
	expect(screen.queryByText(/Speak today/)).toBeNull();
	expect(screen.queryByText(/days running/)).toBeNull();
	expect(screen.queryByText(/best/)).toBeNull();
	expect(screen.queryByRole('list', { name: 'Today’s sessions' })).toBeNull();
});

test('a one-day streak reads in the singular', async () => {
	stub({ today: view({ streak: { current: 1, longest: 4 } }) });
	render(Page);
	await screen.findByText('best');
	expect(byText('1 day running')).toBeInTheDocument();
	expect(byText('best 4')).toBeInTheDocument();
});

// The health gate, carried over from the placeholder page

test('claude login failure alone does not gate', async () => {
	stub({ health: [ffmpeg, installed, loginFailing, modelReady, dataDir] });
	render(Page);
	expect(await screen.findByRole('link', { name: 'Start speaking' })).toHaveAttribute(
		'href',
		'/record'
	);
	expect(screen.getByRole('heading', { name: known.prompt })).toBeInTheDocument();
	expect(screen.queryByRole('heading', { name: 'Getting ready' })).toBeNull();
	const note = screen.getByText(
		(_, el) =>
			el?.tagName === 'P' &&
			el.textContent === 'Reviews will wait until Claude is signed in: run claude auth login.'
	);
	expect(within(note).getByText('claude auth login').tagName).toBe('CODE');
	expect(screen.queryByRole('region', { name: 'Health' })).toBeNull();
});

test('no claude auth login advice while the login check is still running', async () => {
	const checking: HealthCheck = {
		name: 'claude_login',
		ok: false,
		detail: 'checking whether claude is logged in',
		fix: 'Re-check in a moment.'
	};
	stub({ health: [ffmpeg, installed, checking, modelReady, dataDir] });
	render(Page);
	expect(await screen.findByRole('link', { name: 'Start speaking' })).toBeInTheDocument();
	expect(screen.queryByText(/Reviews will wait/)).toBeNull();
	expect(screen.queryByText('claude auth login')).toBeNull();
	// The check finishes: not signed in after all, so now it says so.
	server.health = [ffmpeg, installed, loginFailing, modelReady, dataDir];
	await vi.advanceTimersByTimeAsync(3000);
	expect(screen.getByText(/Reviews will wait until Claude is signed in/)).toBeInTheDocument();
});

test('when every check passes there is no health panel and no coach note', async () => {
	stub();
	render(Page);
	expect(await screen.findByRole('link', { name: 'Start speaking' })).toBeInTheDocument();
	expect(screen.queryByRole('region', { name: 'Health' })).toBeNull();
	expect(screen.queryByText(/Reviews will wait/)).toBeNull();
});

test('Re-check asks for a deep check', async () => {
	stub({ health: [ffmpeg, installed, loginOk, modelDownloading, dataDir] });
	render(Page);
	await screen.findByText('Downloading the speech model: 42%');
	await fireEvent.click(screen.getByRole('button', { name: 'Re-check' }));
	expect(urls().filter((u) => u.startsWith('/api/health'))).toEqual([
		'/api/health?deep=1',
		'/api/health?deep=1'
	]);
});

test('Try loading again asks the server to load the model', async () => {
	stub({ health: [ffmpeg, installed, loginOk, modelError, dataDir] });
	render(Page);
	await fireEvent.click(await screen.findByRole('button', { name: 'Try loading again' }));
	await vi.advanceTimersByTimeAsync(0);
	expect(urls()).toContain('/api/model/load');
});

test('a failed model retry has its own message, not a health-check failure', async () => {
	stub({
		health: [ffmpeg, installed, loginOk, modelError, dataDir],
		modelLoad: () => json({ error: 'internal' }, 500)
	});
	render(Page);
	await fireEvent.click(await screen.findByRole('button', { name: 'Try loading again' }));
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByText('Could not restart the model load.')).toBeInTheDocument();
	expect(screen.queryByText(/could not check health/)).toBeNull();
});
