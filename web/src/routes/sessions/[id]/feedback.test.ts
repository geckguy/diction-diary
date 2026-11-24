import { fireEvent, render, screen, within } from '@testing-library/svelte';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { Finding, ReviewResponse, SessionDetail, Word } from '#lib/api.ts';
import Page from './+page.svelte';

const page = vi.hoisted(() => ({
	params: { id: '42' } as Record<string, string>,
	url: new URL('http://127.0.0.1/sessions/42')
}));
vi.mock('$app/state', () => ({ page }));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));

const w = (index: number, text: string, start: number, end: number): Word => ({
	index,
	text,
	start,
	end,
	confidence: null
});
const words: Word[] = [
	w(0, '[UM]', 0.0, 0.2),
	w(1, 'So', 0.3, 0.5),
	w(2, 'I', 0.6, 0.7),
	w(3, 'think', 0.8, 1.0),
	w(4, 'the', 1.1, 1.2),
	w(5, 'trip', 1.3, 1.6),
	w(6, 'was', 3.0, 3.2),
	w(7, 'great.', 3.3, 3.6),
	w(8, '[breath]', 3.8, 4.0),
	w(9, 'Mountains', 4.25, 4.6)
];

const findings: Finding[] = [
	{
		id: 1,
		kind: 'filler',
		term: 'um',
		start_idx: 0,
		end_idx: 0,
		source: 'python',
		confidence: 'high',
		verdict: 'confirmed',
		note: null
	},
	{
		id: 2,
		kind: 'starter',
		term: 'so',
		start_idx: 1,
		end_idx: 1,
		source: 'python',
		confidence: 'candidate',
		verdict: 'rejected',
		note: '‘So’ starts the story here.'
	},
	{
		id: 3,
		kind: 'hedge',
		term: 'I think',
		start_idx: 2,
		end_idx: 3,
		source: 'python',
		confidence: 'high',
		verdict: null,
		note: null
	},
	{
		id: null,
		kind: 'overused',
		term: 'great',
		start_idx: 7,
		end_idx: 7,
		source: 'llm',
		confidence: null,
		verdict: 'added',
		note: 'Pick a sharper word.'
	}
];

const review: ReviewResponse = {
	finding_verdicts: [],
	added_findings: [],
	gist: 'A clear story that hedges at the start.',
	issues: [
		{
			title: 'Hedged opening',
			quote: 'I think the trip',
			start_idx: 2,
			end_idx: 5,
			why: 'It undercuts the claim.',
			better_version: 'The trip was the best I took.'
		},
		{
			title: 'Vague praise',
			quote: 'great',
			start_idx: null,
			end_idx: null,
			why: 'Great says little.',
			better_version: 'Breathtaking.'
		}
	],
	strengths: [{ title: 'Vivid ending', quote: 'Mountains', note: 'A strong image.' }],
	progress: '',
	focus_followed: 'n/a',
	focus_next: { title: 'Open with the claim', instruction: 'Say the point first.' },
	suggestions: [{ original: 'great', suggested: 'breathtaking' }],
	rubric: { clarity: 4, structure: 3, concision: 2, vocabulary: 3, confidence: 5, fluency: 1 },
	notebook: ''
};

const base: SessionDetail = {
	id: 42,
	date: '2026-11-24',
	attempt: 1,
	parent_session_id: null,
	status: 'done',
	error: null,
	duration_s: 95,
	topic: {
		id: 't1',
		prompt: 'The best trip you ever took',
		domain: 'travel',
		format: 'story',
		familiarity: 'known',
		primer: null
	},
	transcript: { text: '', words, language: 'en' },
	findings,
	metrics: {
		python: { duration_s: 95, wpm: 132.4, longest_pause_s: 1.42, fillers_certain_per_min: 0.6 },
		llm: { llm_fillers_confirmed_per_min: 1.3 }
	},
	review
};

const pending: SessionDetail = {
	...base,
	status: 'analysing',
	transcript: null,
	findings: [],
	metrics: { python: {}, llm: {} },
	review: null
};
const coachPending: SessionDetail = {
	...base,
	status: 'coach_pending',
	error: 'coach_timeout',
	findings: findings
		.filter((f) => f.source === 'python')
		.map((f) => ({ ...f, verdict: null, note: null })),
	metrics: { python: base.metrics.python, llm: {} },
	review: null
};
const failed = (error: string): SessionDetail => ({
	...pending,
	status: 'failed',
	error
});

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

/** A session, or an error status the GET answers with. */
let replies: (SessionDetail | number)[];
let audioMissing: boolean;
/** Audio fetches that fail with a 500 before one succeeds. */
let audioFailures: number;
let retryReply: () => Response;
let fetch: ReturnType<typeof vi.fn>;
let play: ReturnType<typeof vi.spyOn>;
let createObjectURL: ReturnType<typeof vi.fn<(b: Blob) => string>>;
let revokeObjectURL: ReturnType<typeof vi.fn<(u: string) => void>>;

const sessionGets = () =>
	fetch.mock.calls.filter(([url, init]) => url === '/api/sessions/42' && !init?.method).length;
const retries = () => fetch.mock.calls.filter(([url]) => url === '/api/sessions/42/retry').length;
const audioGets = () => fetch.mock.calls.filter(([url]) => url === '/api/sessions/42/audio').length;

beforeEach(() => {
	vi.useFakeTimers();
	page.params = { id: '42' };
	replies = [base];
	audioMissing = false;
	audioFailures = 0;
	retryReply = () => json({ id: 42, status: 'analysing' });
	fetch = vi.fn(async (url: string, init?: RequestInit) => {
		if (url === '/api/sessions/42' && !init?.method) {
			const next = replies.length > 1 ? replies.shift()! : replies[0];
			return typeof next === 'number' ? json({ error: 'internal' }, next) : json(next);
		}
		if (url === '/api/sessions/42/retry' && init?.method === 'POST') {
			return retryReply();
		}
		if (url === '/api/sessions/42/audio') {
			if (audioMissing) return json({ error: 'not_found' }, 404);
			if (audioFailures > 0) {
				audioFailures--;
				return json({ error: 'internal' }, 500);
			}
			return new Response('x', { status: 200, headers: { 'Content-Type': 'audio/webm' } });
		}
		return json({ error: 'not_found' }, 404);
	});
	vi.stubGlobal('fetch', fetch);
	createObjectURL = vi.fn((_b: Blob) => 'blob:take');
	revokeObjectURL = vi.fn((_u: string) => {});
	const RealURL = URL;
	vi.stubGlobal(
		'URL',
		class extends RealURL {
			static createObjectURL = createObjectURL;
			static revokeObjectURL = revokeObjectURL;
		}
	);
	play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined);
});

afterEach(() => {
	vi.useRealTimers();
	vi.unstubAllGlobals();
	vi.restoreAllMocks();
});

/** Advances fake time, then lets the fetch → blob chains finish. */
async function settle(ms = 0) {
	await vi.advanceTimersByTimeAsync(ms);
	for (let i = 0; i < 5; i++) await vi.advanceTimersByTimeAsync(0);
}

test('polls until done then renders gist, issues, focus, rubric', async () => {
	replies = [pending, { ...pending, status: 'analysing' }, base];
	render(Page);
	await settle();
	expect(screen.getByRole('status')).toHaveTextContent('Analysing and reviewing');
	const stages = screen.getByRole('list', { name: 'Stages' });
	expect(
		within(stages)
			.getAllByRole('listitem')
			.map((li) => li.textContent?.trim())
	).toEqual([
		expect.stringContaining('Transcribing'),
		expect.stringContaining('Analysing'),
		expect.stringContaining('Reviewing')
	]);
	expect(sessionGets()).toBe(1);

	await settle(1000);
	expect(sessionGets()).toBe(2);
	expect(screen.queryByText(review.gist)).toBeNull();

	await settle(1000);
	expect(sessionGets()).toBe(3);
	expect(screen.getByText(review.gist)).toBeInTheDocument();
	expect(screen.getByRole('heading', { name: 'What to change' })).toBeInTheDocument();
	expect(screen.getByText('Hedged opening')).toBeInTheDocument();
	expect(screen.getByText('The trip was the best I took.')).toBeInTheDocument();
	expect(screen.getByText('Open with the claim')).toBeInTheDocument();
	expect(screen.getByText('Say the point first.')).toBeInTheDocument();
	const rubric = screen.getByRole('group', { name: 'Rubric' });
	expect(rubric).toHaveTextContent('Clarity');
	expect(rubric).toHaveTextContent('4/5');
	expect(rubric).toHaveTextContent('Fluency');
	expect(rubric).toHaveTextContent('1/5');
	// the numbers row: the coach's filler rate, since it reviewed
	const numbers = screen.getByRole('group', { name: 'Numbers' });
	expect(numbers).toHaveTextContent('1:35');
	expect(numbers).toHaveTextContent('132');
	expect(numbers).toHaveTextContent('1.3');
	expect(numbers).toHaveTextContent('1.4 s');
	expect(within(numbers).getByText('Fillers per min')).toBeInTheDocument();
	expect(numbers).not.toHaveTextContent(/Analyser count/);
	// progress is empty, so hidden
	expect(screen.queryByRole('heading', { name: 'Progress' })).toBeNull();
	expect(screen.getByRole('link', { name: 'Try again' })).toHaveAttribute(
		'href',
		'/record?parent=42'
	);
	expect(screen.getByRole('link', { name: 'Back to today' })).toHaveAttribute('href', '/');

	await settle(3000);
	expect(sessionGets()).toBe(3);
});

test('the arrows are hidden SVGs: the better version and each suggestion read as text', async () => {
	render(Page);
	await settle();
	const better = screen
		.getByText('The trip was the best I took.')
		.closest('.better') as HTMLElement;
	expect(better.textContent).toBe('Better: The trip was the best I took.');
	const arrow = better.querySelector('svg');
	expect(arrow).toHaveAttribute('aria-hidden', 'true');
	expect(arrow).toHaveClass('arrow');
	for (const li of within(screen.getByRole('list', { name: 'Words to try' })).getAllByRole(
		'listitem'
	)) {
		expect(li.textContent).not.toContain('→');
		expect(li.querySelector('svg.arrow')).toHaveAttribute('aria-hidden', 'true');
	}
});

test('a reload mid-pipeline resumes polling', async () => {
	replies = [{ ...pending, status: 'transcribing' }, base];
	render(Page);
	await settle();
	expect(screen.getByRole('status')).toHaveTextContent('Transcribing');
	await settle(1000);
	expect(screen.getByText(review.gist)).toBeInTheDocument();
});

test('coach_pending shows Re-run review and calls retry', async () => {
	replies = [coachPending, pending, base];
	render(Page);
	await settle();
	expect(
		screen.getByText(/The coach couldn.t review this yet \(it took too long\)/)
	).toBeInTheDocument();
	// the transcript and numbers still show, with the analyser's own filler rate
	expect(screen.getByRole('group', { name: 'Numbers' })).toHaveTextContent('0.6');
	expect(screen.getByText('Fillers per min')).toBeInTheDocument();
	expect(screen.queryByText('Certain fillers per min')).toBeNull();
	expect(screen.getByRole('group', { name: 'Numbers' })).toHaveTextContent(
		/Analyser count; the coach hasn.t reviewed it yet\./
	);
	expect(screen.getByRole('list', { name: 'What the marks mean' })).toBeInTheDocument();
	const hedge = screen.getByRole('button', { name: /hedge/i });
	expect(hedge).toHaveTextContent('not reviewed');
	// a fresh take is offered beside Re-run review
	const notice = screen.getByRole('region', { name: 'Review pending' });
	expect(within(notice).getByRole('button', { name: 'Re-run review' })).toBeInTheDocument();
	expect(within(notice).getByRole('link', { name: 'Try again' })).toHaveAttribute(
		'href',
		'/record?parent=42'
	);

	await settle(5000);
	expect(sessionGets()).toBe(1);

	await fireEvent.click(screen.getByRole('button', { name: 'Re-run review' }));
	await settle();
	expect(retries()).toBe(1);
	expect(screen.getByRole('status')).toHaveTextContent('Analysing and reviewing');
	await settle(1000);
	expect(screen.getByText(review.gist)).toBeInTheDocument();
});

test.each([
	['coach_exit', 'Claude exited with an error'],
	['coach_invalid', 'it returned something unusable']
])('coach_pending reason %s reads "%s"', async (error, reason) => {
	replies = [{ ...coachPending, error }];
	render(Page);
	await settle();
	expect(screen.getByText(new RegExp(`\\(${reason}\\)`))).toBeInTheDocument();
});

test('no_speech shows Record again and no Retry', async () => {
	replies = [failed('no_speech')];
	render(Page);
	await settle();
	expect(screen.getByText(/We didn.t hear enough speech to review\./)).toBeInTheDocument();
	// The same topic, as the next attempt of this session: the Try again path.
	expect(screen.getByRole('link', { name: 'Record again' })).toHaveAttribute(
		'href',
		`/record?parent=${base.id}`
	);
	expect(screen.queryByRole('button', { name: 'Retry' })).toBeNull();
	await settle(3000);
	expect(sessionGets()).toBe(1);
});

test.each([
	['transcription', 'Something went wrong while transcribing. Your recording is kept.'],
	// An internal failure can come after transcription, so it names no stage.
	['internal', 'Something went wrong while processing this take. Your recording is kept.']
])('%s failure says so and shows Retry', async (error, copy) => {
	replies = [failed(error), pending, base];
	render(Page);
	await settle();
	expect(screen.getByText(copy)).toBeInTheDocument();
	expect(screen.queryByRole('link', { name: 'Record again' })).toBeNull();
	await fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
	await settle();
	expect(retries()).toBe(1);
	await settle(1000);
	expect(screen.getByText(review.gist)).toBeInTheDocument();
});

test('issue with null spans has no Hear it', async () => {
	render(Page);
	await settle();
	const issues = within(screen.getByRole('list', { name: 'What to change' })).getAllByRole(
		'listitem'
	);
	expect(within(issues[0]).getByRole('button', { name: 'Hear it' })).toBeInTheDocument();
	expect(within(issues[1]).queryByRole('button', { name: 'Hear it' })).toBeNull();
	expect(within(issues[1]).getByText(/great/)).toBeInTheDocument();
});

test('clicking a word seeks audio to word.start', async () => {
	render(Page);
	await settle();
	expect(createObjectURL).toHaveBeenCalledTimes(1);
	const audio = document.querySelector('audio')!;
	expect(audio).toHaveAttribute('src', 'blob:take');

	const transcript = screen.getByTestId('transcript');
	await fireEvent.click(within(transcript).getByText('Mountains'));
	expect(audio.currentTime).toBe(4.25);
	expect(play).toHaveBeenCalledTimes(1);

	// a word inside a mark plays from that word
	await fireEvent.click(within(transcript).getByText('think'));
	expect(audio.currentTime).toBe(0.8);

	// Hear it plays from the issue's first word
	await fireEvent.click(screen.getByRole('button', { name: 'Hear it' }));
	expect(audio.currentTime).toBe(0.6);
	expect(play).toHaveBeenCalledTimes(3);
});

test('unmounting revokes the audio URL', async () => {
	const { unmount } = render(Page);
	await settle();
	unmount();
	expect(revokeObjectURL).toHaveBeenCalledWith('blob:take');
});

test('a session without audio hides playback with a quiet note', async () => {
	audioMissing = true;
	render(Page);
	await settle();
	expect(document.querySelector('audio')).toBeNull();
	expect(screen.getByText(/No recording is stored for this session/)).toBeInTheDocument();
	expect(screen.queryByRole('button', { name: 'Hear it' })).toBeNull();
	// the feedback itself still shows
	expect(screen.getByText(review.gist)).toBeInTheDocument();
});

test('a mark is one focusable unit whose note lists every finding, announced once', async () => {
	render(Page);
	await settle();
	const um = screen.getByRole('button', { name: /filler/i });
	expect(um).toHaveTextContent('um');
	expect(um.querySelector('mark')).toHaveClass('k-filler');
	expect(um).toHaveTextContent(/found automatically \(sure\)/);
	expect(um).not.toHaveTextContent(/python/i);
	expect(screen.getByRole('button', { name: /hedge/i })).toHaveTextContent(
		/found automatically \(sure\); not reviewed/
	);
	expect(um).toHaveTextContent(/coach confirmed/);
	expect(um.textContent?.match(/filler/gi)).toHaveLength(1);

	const great = screen.getByRole('button', { name: /overused/i });
	expect(great).toHaveTextContent(/added by the coach/);
	expect(great).toHaveTextContent('Pick a sharper word.');
});

test('[UM] reads um, [breath] is muted, and a long silence shows a marker', async () => {
	render(Page);
	await settle();
	const transcript = screen.getByTestId('transcript');
	expect(transcript).not.toHaveTextContent('[UM]');
	expect(within(transcript).getByText('(breath)')).toHaveClass('nonspeech');
	expect(within(transcript).getByText('·1.4s')).toBeInTheDocument();
});

test('dismissed marks and their margin notes show only behind the toggle', async () => {
	render(Page);
	await settle();
	expect(screen.queryByRole('button', { name: /starter/i })).toBeNull();
	const margin = screen.getByRole('complementary', { name: 'Margin notes' });
	const notes = () =>
		within(within(margin).getByRole('list', { name: 'From your coach' }))
			.getAllByRole('listitem')
			.map((li) => li.textContent);
	expect(notes()).toEqual(['Added as overused words: “great”. Pick a sharper word.']);
	expect(margin).not.toHaveTextContent('‘So’ starts the story here.');
	expect(within(margin).getByRole('list', { name: 'What the marks mean' })).toBeInTheDocument();

	await fireEvent.click(screen.getByRole('checkbox', { name: 'Show dismissed marks' }));
	const so = screen.getByRole('button', { name: /starter/i });
	expect(so).toHaveTextContent(/coach dismissed it/);
	expect(notes()).toEqual([
		'Dismissed as starters: “so”. ‘So’ starts the story here.',
		'Added as overused words: “great”. Pick a sharper word.'
	]);
});

test('coach notes with the same text are one line', async () => {
	const starts = (id: number, term: string, at: number): Finding => ({
		id,
		kind: 'filler',
		term,
		start_idx: at,
		end_idx: at,
		source: 'python',
		confidence: 'candidate',
		verdict: 'rejected',
		note: 'Starts the sentence here.'
	});
	replies = [
		{ ...base, findings: [starts(11, 'so', 1), starts(12, 'the', 4), starts(13, 'was', 6)] }
	];
	render(Page);
	await settle();
	await fireEvent.click(screen.getByRole('checkbox', { name: 'Show dismissed marks' }));
	const list = screen.getByRole('list', { name: 'From your coach' });
	expect(
		within(list)
			.getAllByRole('listitem')
			.map((li) => li.textContent)
	).toEqual(['Dismissed as fillers: “so”, “the”, “was”. Starts the sentence here.']);
});

test('an attempt 2 links to its parent', async () => {
	replies = [{ ...base, attempt: 2, parent_session_id: 7 }];
	render(Page);
	await settle();
	expect(screen.getByText('Attempt 2')).toBeInTheDocument();
	expect(screen.getByRole('link', { name: 'See the earlier attempt' })).toHaveAttribute(
		'href',
		'/sessions/7'
	);
});

test('an unknown session says so', async () => {
	page.params = { id: '999' };
	render(Page);
	await settle();
	expect(screen.getByText('There is no session 999.')).toBeInTheDocument();
});

/** Makes `(max-width: 760px)` match, as on a phone. */
function narrow() {
	vi.stubGlobal('matchMedia', (q: string) => ({
		matches: q === '(max-width: 760px)',
		media: q,
		addEventListener: () => {},
		removeEventListener: () => {}
	}));
}
const before = (a: Node, b: Node) =>
	Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);

test('wide: the legend and the focus sit in the margin', async () => {
	render(Page);
	await settle();
	const margin = screen.getByRole('complementary', { name: 'Margin notes' });
	expect(within(margin).getByRole('list', { name: 'What the marks mean' })).toBeInTheDocument();
	expect(within(margin).getByText('Open with the claim')).toBeInTheDocument();
	expect(within(margin).getByRole('group', { name: 'Rubric' })).toBeInTheDocument();
});

test('narrow: the legend sits above Your words, the focus after the gist, the rubric last', async () => {
	narrow();
	render(Page);
	await settle();
	const main = screen.getByRole('main');
	const margin = screen.getByRole('complementary', { name: 'Margin notes' });
	// one copy of each, in reading order
	const legend = screen.getByRole('list', { name: 'What the marks mean' });
	const focus = screen.getByText('Open with the claim');
	expect(main).toContainElement(legend);
	expect(main).toContainElement(focus);
	expect(margin).toContainElement(screen.getByRole('group', { name: 'Rubric' }));
	expect(margin).toContainElement(screen.getByRole('list', { name: 'From your coach' }));

	const gist = screen.getByText(review.gist);
	const issues = screen.getByRole('heading', { name: 'What to change' });
	const words = screen.getByRole('heading', { name: 'Your words' });
	expect(before(gist, focus)).toBe(true);
	expect(before(focus, issues)).toBe(true);
	expect(before(legend, words)).toBe(true);
	expect(before(screen.getByRole('group', { name: 'Numbers' }), legend)).toBe(true);
	expect(before(main, margin)).toBe(true);
});

test('narrow on coach_pending: the legend still sits above Your words', async () => {
	narrow();
	replies = [coachPending];
	render(Page);
	await settle();
	const legend = screen.getByRole('list', { name: 'What the marks mean' });
	expect(screen.getByRole('main')).toContainElement(legend);
	expect(before(legend, screen.getByRole('heading', { name: 'Your words' }))).toBe(true);
});

test('a failed audio fetch offers Try again, which fetches it again', async () => {
	audioFailures = 1;
	render(Page);
	await settle();
	expect(audioGets()).toBe(1);
	expect(document.querySelector('audio')).toBeNull();
	expect(screen.getByText(/The recording could not be loaded/)).toBeInTheDocument();
	const again = screen.getByRole('button', { name: /Try again/ });
	expect(again).toHaveAccessibleName('Try again to load the recording');
	// the record-again link is a different control
	expect(screen.getByRole('link', { name: 'Try again' })).toHaveAttribute(
		'href',
		'/record?parent=42'
	);

	await fireEvent.click(again);
	await settle();
	expect(audioGets()).toBe(2);
	expect(document.querySelector('audio')).toHaveAttribute('src', 'blob:take');
	expect(screen.queryByText(/The recording could not be loaded/)).toBeNull();
	expect(screen.getByRole('button', { name: 'Hear it' })).toBeInTheDocument();
});

test('a missing recording (404) offers no Try again', async () => {
	audioMissing = true;
	render(Page);
	await settle();
	expect(screen.queryByRole('button', { name: /Try again/ })).toBeNull();
});

test('poll errors back off after five in a row and reset on success', async () => {
	// six failures, then the pipeline is still running, then done
	replies = [500, 500, 500, 500, 500, 500, 500, pending, 500, base];
	render(Page);
	await settle();
	expect(sessionGets()).toBe(1);
	// failures 1 to 5 retry after a second each
	for (let n = 2; n <= 6; n++) {
		await settle(1000);
		expect(sessionGets()).toBe(n);
	}
	// the sixth failure waits 2 s
	await settle(1999);
	expect(sessionGets()).toBe(6);
	await settle(1);
	expect(sessionGets()).toBe(7);
	// the seventh waits 4 s
	await settle(3999);
	expect(sessionGets()).toBe(7);
	await settle(1);
	expect(sessionGets()).toBe(8);
	// a success polls again after a second, and resets the count
	await settle(1000);
	expect(sessionGets()).toBe(9);
	await settle(1000);
	expect(sessionGets()).toBe(10);
	expect(screen.getByText(review.gist)).toBeInTheDocument();
});

test('a poll error before the first answer says so and keeps trying', async () => {
	replies = [500, base];
	render(Page);
	await settle();
	expect(
		screen.getByText('Could not load this session: internal. Trying again.')
	).toBeInTheDocument();
	await settle(1000);
	expect(screen.getByText(review.gist)).toBeInTheDocument();
	expect(screen.queryByText(/Trying again/)).toBeNull();
});

test('a poll error mid-pipeline keeps the page and says it lost touch', async () => {
	replies = [pending, 500, base];
	render(Page);
	await settle();
	await settle(1000);
	expect(screen.getByText('Lost touch with the server. Trying again.')).toBeInTheDocument();
	expect(screen.getByRole('status')).toHaveTextContent('Analysing and reviewing');
	await settle(1000);
	expect(screen.queryByText(/Lost touch/)).toBeNull();
	expect(screen.getByText(review.gist)).toBeInTheDocument();
});

test('a 409 cannot_retry says the session can’t be retried', async () => {
	replies = [coachPending];
	retryReply = () => json({ error: 'cannot_retry' }, 409);
	render(Page);
	await settle();
	await fireEvent.click(screen.getByRole('button', { name: 'Re-run review' }));
	await settle();
	expect(retries()).toBe(1);
	expect(screen.getByText('This session can’t be retried right now.')).toBeInTheDocument();
	expect(screen.getByRole('button', { name: 'Re-run review' })).not.toBeDisabled();
});

test('a mark’s note is moved left so it stays inside the transcript', async () => {
	render(Page);
	await settle();
	const transcript = screen.getByTestId('transcript');
	const great = screen.getByRole('button', { name: /overused/i });
	const note = great.querySelector('.note') as HTMLElement;
	const rect = (left: number, width: number) =>
		({ left, right: left + width, width, top: 0, bottom: 20, height: 20 }) as DOMRect;
	vi.spyOn(transcript, 'getBoundingClientRect').mockReturnValue(rect(16, 368));
	vi.spyOn(great, 'getClientRects').mockReturnValue([rect(300, 40)] as unknown as DOMRectList);
	vi.spyOn(note, 'getBoundingClientRect').mockReturnValue(rect(300, 200));

	await fireEvent.focus(great);
	expect(great.style.getPropertyValue('--note-shift')).toBe('-116px');

	// a mark with room keeps its note under it
	vi.spyOn(great, 'getClientRects').mockReturnValue([rect(40, 40)] as unknown as DOMRectList);
	await fireEvent.pointerEnter(great);
	expect(great.style.getPropertyValue('--note-shift')).toBe('0px');
});
