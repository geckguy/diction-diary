import { fireEvent, render, screen } from '@testing-library/svelte';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { SessionDetail, Settings, TodayView, Topic } from '#lib/api.ts';
import { FakeAudioContext, FakeMediaRecorder, FakeStream } from '#lib/record/fakes.ts';
import Page from './+page.svelte';

const goto = vi.hoisted(() => vi.fn());
vi.mock('$app/navigation', () => ({ goto }));
const page = vi.hoisted(() => ({ url: new URL('http://127.0.0.1/record') }));
vi.mock('$app/state', () => ({ page }));

const topic: Topic = {
	id: 't-known',
	prompt: 'Is it ever right to break a promise?',
	domain: 'philosophy',
	format: 'opinion',
	familiarity: 'known',
	primer: null
};
const parentTopic: Topic = { ...topic, id: 't-parent', prompt: 'The best meal you ever cooked' };

const settings: Settings = {
	model: 'sonnet',
	effort: 'medium',
	prep_seconds: 60,
	min_record_seconds: 30,
	target_record_seconds: 90,
	max_record_seconds: 150,
	short_warning_seconds: 20
};

const today: TodayView = {
	date: '2026-11-24',
	topic,
	last_focus: null,
	streak: { current: 0, longest: 0 },
	sessions_today: []
};

const parent: SessionDetail = {
	id: 7,
	date: '2026-11-24',
	attempt: 1,
	parent_session_id: null,
	status: 'done',
	error: null,
	duration_s: 80,
	topic: parentTopic,
	transcript: null,
	findings: [],
	metrics: { python: {}, llm: {} },
	review: null
};

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

let fetch: ReturnType<typeof vi.fn>;
let uploads: FormData[];
let uploadReplies: (() => Response)[];
let settingsFail: boolean;
let streams: FakeStream[];
let getUserMedia: ReturnType<typeof vi.fn>;

function stubServer() {
	fetch = vi.fn(async (url: string, init?: RequestInit) => {
		const path = url.split('?', 1)[0];
		if (path === '/api/settings') {
			if (settingsFail) return json({ error: 'internal' }, 500);
			return json({
				settings,
				fixed: { provider: 'claude_code', transcriber: 'parakeet' },
				choices: { model: ['sonnet'], effort: ['medium'] }
			});
		}
		if (path === '/api/today') return json(today);
		if (path === '/api/sessions/7') return json(parent);
		if (path === '/api/sessions' && init?.method === 'POST') {
			uploads.push(init.body as FormData);
			return (uploadReplies.shift() ?? (() => json({ id: 42 }, 201)))();
		}
		return json({ error: 'not_found' }, 404);
	});
	vi.stubGlobal('fetch', fetch);
}

function stubMedia() {
	streams = [];
	getUserMedia = vi.fn(async () => {
		const s = new FakeStream();
		streams.push(s);
		return s;
	});
	vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
	vi.stubGlobal('MediaRecorder', FakeMediaRecorder);
	vi.stubGlobal('AudioContext', FakeAudioContext);
	const RealURL = URL;
	vi.stubGlobal(
		'URL',
		class extends RealURL {
			static createObjectURL = vi.fn(() => 'blob:take');
			static revokeObjectURL = vi.fn();
		}
	);
}

const key = (k: string, target: Element = document.body) => fireEvent.keyDown(target, { key: k });
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const urls = () => fetch.mock.calls.map((c) => c[0] as string);

async function startRecording() {
	await fireEvent.click(await screen.findByRole('button', { name: 'Start recording' }));
	await vi.advanceTimersByTimeAsync(3100);
	expect(screen.getByText('Recording')).toBeInTheDocument();
}

/** Records `seconds` and stops; resolves once the take is ready. */
async function take(seconds: number) {
	await startRecording();
	await vi.advanceTimersByTimeAsync(seconds * 1000);
	await fireEvent.click(button('Stop'));
	await vi.advanceTimersByTimeAsync(0);
}

beforeEach(() => {
	vi.useFakeTimers();
	goto.mockClear();
	page.url = new URL('http://127.0.0.1/record');
	uploads = [];
	uploadReplies = [];
	settingsFail = false;
	FakeMediaRecorder.reset();
	FakeAudioContext.reset();
	stubServer();
	stubMedia();
});

afterEach(() => {
	vi.useRealTimers();
	vi.unstubAllGlobals();
	document.body.innerHTML = '';
});

// The brief's two

test('upload failure shows Try again and resubmits same blob', async () => {
	uploadReplies.push(() => json({ error: 'internal' }, 500));
	render(Page);
	expect(await screen.findByText(topic.prompt)).toBeInTheDocument();
	await take(45);

	expect(document.querySelector('audio')).toHaveAttribute('src', 'blob:take');
	await fireEvent.click(button('Submit'));
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByText(/Could not upload the recording: internal/)).toBeInTheDocument();
	expect(screen.getByText(/The take is kept/)).toBeInTheDocument();
	expect(goto).not.toHaveBeenCalled();

	await fireEvent.click(button('Try again'));
	await vi.advanceTimersByTimeAsync(0);
	expect(uploads).toHaveLength(2);
	const [a, b] = uploads.map((f) => f.get('audio') as File);
	expect(await a.text()).toBe('take-bytes');
	expect(await b.text()).toBe('take-bytes');
	expect(uploads[1].get('topic_id')).toBe('t-known');
	expect(uploads[1].get('parent_session_id')).toBeNull();
	expect(FakeMediaRecorder.instances).toHaveLength(1); // not re-recorded
	expect(goto).toHaveBeenCalledExactlyOnceWith('/sessions/42');
	// The mic is released after the upload succeeds.
	expect(streams.every((s) => s.tracks.every((t) => t.stopped))).toBe(true);
	expect(FakeAudioContext.instances.every((c) => c.state === 'closed')).toBe(true);
});

test('parent param uploads with parent_session_id', async () => {
	page.url = new URL('http://127.0.0.1/record?parent=7');
	render(Page);
	expect(await screen.findByText(parentTopic.prompt)).toBeInTheDocument();
	expect(screen.getByText('Try again')).toBeInTheDocument();
	expect(urls()).not.toContain('/api/today');
	await take(45);
	await key('Enter');
	await vi.advanceTimersByTimeAsync(0);
	expect(uploads).toHaveLength(1);
	expect(uploads[0].get('parent_session_id')).toBe('7');
	expect(uploads[0].get('topic_id')).toBeNull();
	expect(goto).toHaveBeenCalledExactlyOnceWith('/sessions/42');
});

// Mic states

test('blocked mic says so and cannot start', async () => {
	getUserMedia.mockImplementation(async () => {
		throw new DOMException('denied', 'NotAllowedError');
	});
	render(Page);
	expect(
		await screen.findByText(
			'Microphone access is blocked for this page. Allow it in the browser’s site settings, then reload.'
		)
	).toBeInTheDocument();
	expect(button('Start recording')).toBeDisabled();
	await key(' ');
	await vi.advanceTimersByTimeAsync(4000);
	expect(screen.queryByText('Recording')).toBeNull();
});

test('a missing microphone says so in plain words', async () => {
	getUserMedia.mockImplementation(async () => {
		throw new DOMException('none', 'NotFoundError');
	});
	render(Page);
	expect(await screen.findByText('No microphone was found.')).toBeInTheDocument();
	expect(button('Start recording')).toBeDisabled();
});

test('no MediaRecorder says the browser cannot record', async () => {
	vi.stubGlobal('MediaRecorder', undefined);
	render(Page);
	expect(await screen.findByText('This browser can’t record audio here.')).toBeInTheDocument();
	expect(button('Start recording')).toBeDisabled();
	expect(getUserMedia).not.toHaveBeenCalled();
});

test('silence for 3 seconds is shown before recording starts', async () => {
	render(Page);
	await screen.findByRole('button', { name: 'Start recording' });
	expect(screen.getByRole('meter', { name: 'Microphone level' })).toBeInTheDocument();
	FakeAudioContext.level = 0;
	await vi.advanceTimersByTimeAsync(2000);
	expect(screen.queryByText('No sound from the microphone for 3 seconds')).toBeNull();
	await vi.advanceTimersByTimeAsync(1200);
	expect(screen.getByText('No sound from the microphone for 3 seconds')).toBeInTheDocument();
	FakeAudioContext.level = 0.2;
	await vi.advanceTimersByTimeAsync(200);
	expect(screen.queryByText('No sound from the microphone for 3 seconds')).toBeNull();
});

// Recording

test('the timer comes from settings and recording stops itself at max', async () => {
	render(Page);
	await startRecording();
	const arc = screen.getByRole('progressbar', { name: 'aim for 1:30' });
	expect(arc).toHaveAttribute('aria-valuemax', '150');
	expect(screen.getByText('0:30')).toBeInTheDocument(); // the min mark
	expect(screen.getAllByText('1:30').length).toBeGreaterThan(0); // the target mark
	await vi.advanceTimersByTimeAsync(151_000);
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.queryByText('Recording')).toBeNull();
	expect(button('Submit')).toBeInTheDocument();
	expect(FakeMediaRecorder.instances[0].state).toBe('inactive');
});

test('a short take offers Submit anyway and Redo', async () => {
	render(Page);
	await take(8);
	expect(screen.getByText(/under 0:20/)).toBeInTheDocument();
	expect(button('Submit anyway')).toBeInTheDocument();
	expect(screen.queryByRole('button', { name: 'Submit' })).toBeNull();
	await key('Enter'); // Enter is for the review only
	expect(uploads).toHaveLength(0);
	await fireEvent.click(button('Submit anyway'));
	await vi.advanceTimersByTimeAsync(0);
	expect(uploads).toHaveLength(1);
	expect(goto).toHaveBeenCalledWith('/sessions/42');
});

test('R while recording redoes: the take is dropped and the mic reopened', async () => {
	render(Page);
	await startRecording();
	await vi.advanceTimersByTimeAsync(10_000);
	await key('r');
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.queryByText('Recording')).toBeNull();
	expect(await screen.findByRole('button', { name: 'Start recording' })).toBeEnabled();
	expect(streams[0].tracks[0].stopped).toBe(true);
	expect(FakeAudioContext.instances[0].state).toBe('closed');
	expect(streams).toHaveLength(2);
	expect(document.querySelector('audio')).toBeNull();
	// Ctrl+R and Cmd+R are the browser's.
	await startRecording();
	await fireEvent.keyDown(document.body, { key: 'r', ctrlKey: true });
	await fireEvent.keyDown(document.body, { key: 'r', metaKey: true });
	expect(screen.getByText('Recording')).toBeInTheDocument();
});

test('Space starts and stops; R from review redoes', async () => {
	render(Page);
	await screen.findByRole('button', { name: 'Start recording' });
	await key(' ');
	await vi.advanceTimersByTimeAsync(3100);
	expect(screen.getByText('Recording')).toBeInTheDocument();
	await vi.advanceTimersByTimeAsync(30_000);
	await key(' ');
	await vi.advanceTimersByTimeAsync(0);
	expect(button('Submit')).toBeInTheDocument();
	await key('R');
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.queryByRole('button', { name: 'Submit' })).toBeNull();
	expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:take');
	expect(uploads).toHaveLength(0);
});

// Prep

test('prep: typing in the scratchpad never triggers keys, and it is cleared at the countdown', async () => {
	page.url = new URL('http://127.0.0.1/record?prep=1');
	render(Page);
	const pad = await screen.findByRole('textbox', { name: /Notes/ });
	expect(screen.getByText('1:00')).toBeInTheDocument();
	await fireEvent.input(pad, { target: { value: 'claim, reason, example' } });
	for (const k of [' ', 'r', 'R', 'Enter']) await key(k, pad);
	await vi.advanceTimersByTimeAsync(10_000);
	expect(screen.getByText('0:50')).toBeInTheDocument();
	await fireEvent.click(button('Start speaking'));
	expect(screen.queryByRole('textbox')).toBeNull();
	await vi.advanceTimersByTimeAsync(3100);
	expect(screen.getByText('Recording')).toBeInTheDocument();
	// Nothing was ever sent from the pad.
	expect(fetch.mock.calls.every((c) => !String(c[1]?.body ?? '').includes('claim'))).toBe(true);
});

test('prep runs out into the countdown by itself', async () => {
	page.url = new URL('http://127.0.0.1/record?prep=1');
	render(Page);
	await screen.findByRole('textbox', { name: /Notes/ });
	await vi.advanceTimersByTimeAsync(60_100);
	expect(screen.queryByRole('textbox')).toBeNull();
	await vi.advanceTimersByTimeAsync(3100);
	expect(screen.getByText('Recording')).toBeInTheDocument();
});

// Lifecycle and errors

test('unmount releases the mic', async () => {
	const { unmount } = render(Page);
	await startRecording();
	unmount();
	expect(streams[0].tracks[0].stopped).toBe(true);
	expect(FakeAudioContext.instances[0].state).toBe('closed');
});

test('settings failure shows the error and Try again, with no recording', async () => {
	settingsFail = true;
	render(Page);
	expect(
		await screen.findByText(/Could not load the recording settings: internal/)
	).toBeInTheDocument();
	expect(screen.queryByRole('button', { name: 'Start recording' })).toBeNull();
	settingsFail = false;
	await fireEvent.click(button('Try again'));
	expect(await screen.findByRole('button', { name: 'Start recording' })).toBeInTheDocument();
});

test('a missing parent session says which load failed', async () => {
	page.url = new URL('http://127.0.0.1/record?parent=99');
	render(Page);
	expect(
		await screen.findByText('Could not load the session to try again: not_found')
	).toBeInTheDocument();
});
