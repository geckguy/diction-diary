import { fireEvent, render, screen } from '@testing-library/svelte';
import { tick } from 'svelte';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { HealthCheck, SessionDetail, Settings, TodayView, Topic } from '#lib/api.ts';
import { FakeAudioContext, FakeMediaRecorder, FakeStream } from '#lib/record/fakes.ts';
import Page from './+page.svelte';

type Nav = {
	type: string;
	to: { url: URL } | null;
	willUnload: boolean;
	cancel: () => void;
};
const goto = vi.hoisted(() => vi.fn());
const guards = vi.hoisted(() => [] as ((nav: Nav) => void)[]);
vi.mock('$app/navigation', () => ({
	goto,
	beforeNavigate: (fn: (nav: Nav) => void) => guards.push(fn)
}));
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

const ok = (name: string, detail: string): HealthCheck => ({ name, ok: true, detail, fix: null });
const allGood = [
	ok('ffmpeg', '/bin/ffmpeg'),
	ok('claude_installed', '/bin/claude'),
	ok('claude_login', 'logged in'),
	ok('transcriber_model', 'ready'),
	ok('data_dir', 'data')
];
const downloading = allGood.map((c) =>
	c.name === 'transcriber_model'
		? { ...c, ok: false, detail: 'downloading 42%', fix: 'Wait for the download.' }
		: c
);

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

let fetch: ReturnType<typeof vi.fn>;
let uploads: FormData[];
let uploadReplies: (() => Response)[];
let settingsFail: boolean;
let health: HealthCheck[];
let streams: FakeStream[];
let getUserMedia: ReturnType<typeof vi.fn>;

function stubServer() {
	fetch = vi.fn(async (url: string, init?: RequestInit) => {
		const path = url.split('?', 1)[0];
		if (path === '/api/health') return json({ ok: health.every((c) => c.ok), checks: health });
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
/** A link click to `path`, as SvelteKit's beforeNavigate sees it; true when it was stopped. */
async function navigate(path: string, type = 'link'): Promise<boolean> {
	const cancel = vi.fn();
	const nav = { type, to: { url: new URL(path, location.origin) }, willUnload: false, cancel };
	guards.forEach((fn) => fn(nav));
	await tick();
	return cancel.mock.calls.length > 0;
}
/** A tab close or reload; true when the page asked the browser to hold it. */
function unload(): boolean {
	const e = new Event('beforeunload', { cancelable: true });
	window.dispatchEvent(e);
	return e.defaultPrevented;
}
/** The page's one polite live region. */
const announced = () => document.getElementById('phase-status');
const confirmBox = () => screen.queryByRole('group', { name: 'Discard this take?' });
const leaveUploadBox = () =>
	screen.queryByRole('group', { name: 'Leave before the upload finishes?' });
/** Holds the next upload's reply until the returned function is called. */
function holdUpload(reply: () => Response = () => json({ id: 42 }, 201)): () => void {
	let release!: () => void;
	const held = new Promise<void>((r) => (release = r));
	fetch.mockImplementationOnce(async (_url: string, init?: RequestInit) => {
		uploads.push(init?.body as FormData);
		await held;
		return reply();
	});
	return release;
}
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const urls = () => fetch.mock.calls.map((c) => c[0] as string);

async function startRecordingRaw() {
	await fireEvent.click(await screen.findByRole('button', { name: 'Start speaking' }));
	await vi.advanceTimersByTimeAsync(3100);
}

async function startRecording() {
	await startRecordingRaw();
	expect(screen.getByText('Recording', { selector: '.live' })).toBeInTheDocument();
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
	guards.length = 0;
	page.url = new URL('http://127.0.0.1/record');
	uploads = [];
	uploadReplies = [];
	settingsFail = false;
	health = allGood;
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
	expect(
		screen.getByText('Could not upload the recording: the server hit an error. The take is kept.')
	).toBeInTheDocument();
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
	expect(button('Start speaking')).toBeDisabled();
	await key(' ');
	await vi.advanceTimersByTimeAsync(4000);
	expect(screen.queryByText('Recording', { selector: '.live' })).toBeNull();
});

test('a missing microphone says so in plain words', async () => {
	getUserMedia.mockImplementation(async () => {
		throw new DOMException('none', 'NotFoundError');
	});
	render(Page);
	expect(await screen.findByText('No microphone was found.')).toBeInTheDocument();
	expect(button('Start speaking')).toBeDisabled();
});

test('no MediaRecorder says the browser cannot record', async () => {
	vi.stubGlobal('MediaRecorder', undefined);
	render(Page);
	expect(await screen.findByText('This browser can’t record audio here.')).toBeInTheDocument();
	expect(button('Start speaking')).toBeDisabled();
	expect(getUserMedia).not.toHaveBeenCalled();
});

test('silence for 3 seconds is shown before recording starts', async () => {
	render(Page);
	await screen.findByRole('button', { name: 'Start speaking' });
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
	expect(screen.queryByText('Recording', { selector: '.live' })).toBeNull();
	expect(button('Submit')).toBeInTheDocument();
	expect(FakeMediaRecorder.instances[0].state).toBe('inactive');
});

test('a short take offers Submit anyway and Redo', async () => {
	render(Page);
	await take(8);
	expect(
		screen.getByText('This take is 0:08, under the 0:20 the analysis needs for useful feedback.')
	).toBeInTheDocument();
	expect(button('Submit anyway')).toBeInTheDocument();
	expect(screen.queryByRole('button', { name: 'Submit' })).toBeNull();
	await key('Enter'); // Enter is for the review only
	expect(uploads).toHaveLength(0);
	await fireEvent.click(button('Submit anyway'));
	await vi.advanceTimersByTimeAsync(0);
	expect(uploads).toHaveLength(1);
	expect(goto).toHaveBeenCalledWith('/sessions/42');
});

test('R while recording asks first; R again drops the take and reopens the mic', async () => {
	render(Page);
	await startRecording();
	await vi.advanceTimersByTimeAsync(10_000);
	await key('r');
	expect(confirmBox()).toBeInTheDocument();
	// Focus lands on the safe answer, so a reflexive Space or Enter keeps the take.
	expect(button('Keep it')).toHaveFocus();
	// The take carries on underneath the question.
	expect(screen.getByText('Recording', { selector: '.live' })).toBeInTheDocument();
	expect(FakeMediaRecorder.instances[0].state).toBe('recording');
	expect(streams[0].tracks[0].stopped).toBe(false);
	// Space at the focused element: the page leaves it to the button (Keep it),
	// and no shortcut fires. The real browser's activation is checked over CDP.
	await key(' ', document.activeElement!);
	await vi.advanceTimersByTimeAsync(0);
	expect(FakeMediaRecorder.instances[0].state).toBe('recording');
	expect(confirmBox()).toBeInTheDocument();

	await key('r');
	await vi.advanceTimersByTimeAsync(0);
	expect(confirmBox()).toBeNull();
	expect(screen.queryByText('Recording', { selector: '.live' })).toBeNull();
	expect(await screen.findByRole('button', { name: 'Start speaking' })).toBeEnabled();
	expect(streams[0].tracks[0].stopped).toBe(true);
	expect(FakeAudioContext.instances[0].state).toBe('closed');
	expect(streams).toHaveLength(2);
	expect(document.querySelector('audio')).toBeNull();
	// Ctrl+R and Cmd+R are the browser's.
	await startRecording();
	await fireEvent.keyDown(document.body, { key: 'r', ctrlKey: true });
	await fireEvent.keyDown(document.body, { key: 'r', metaKey: true });
	expect(confirmBox()).toBeNull();
	expect(screen.getByText('Recording', { selector: '.live' })).toBeInTheDocument();
});

test('Esc or Keep it cancels the confirm: the recording carries on and focus returns to Redo', async () => {
	render(Page);
	await startRecording();
	await vi.advanceTimersByTimeAsync(5_000);
	await key('R');
	expect(confirmBox()).toBeInTheDocument();
	await key('Escape');
	expect(confirmBox()).toBeNull();
	expect(button('Redo')).toHaveFocus();
	await fireEvent.click(button('Redo'));
	expect(button('Keep it')).toHaveFocus();
	await key(' ', document.activeElement!); // Space on the focused button is its own
	await key('Enter', document.activeElement!);
	expect(confirmBox()).toBeInTheDocument();
	await fireEvent.click(button('Keep it'));
	expect(confirmBox()).toBeNull();
	expect(button('Redo')).toHaveFocus();
	expect(FakeMediaRecorder.instances).toHaveLength(1);
	expect(FakeMediaRecorder.instances[0].state).toBe('recording');
	// The clock kept going the whole time.
	await vi.advanceTimersByTimeAsync(20_000);
	await fireEvent.click(button('Stop'));
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByText('0:25')).toBeInTheDocument();
	expect(button('Submit')).toBeInTheDocument();
});

test('the Redo buttons are named Redo, with R as their shortcut', async () => {
	render(Page);
	await take(30);
	const redo = button('Redo');
	expect(redo).toHaveAttribute('aria-keyshortcuts', 'R');
	expect(redo.querySelector('kbd')).toHaveAttribute('aria-hidden', 'true');
});

test('Space starts and stops; R from review asks, and Discard drops the take', async () => {
	render(Page);
	await screen.findByRole('button', { name: 'Start speaking' });
	await key(' ');
	await vi.advanceTimersByTimeAsync(3100);
	expect(screen.getByText('Recording', { selector: '.live' })).toBeInTheDocument();
	await vi.advanceTimersByTimeAsync(30_000);
	await key(' ');
	await vi.advanceTimersByTimeAsync(0);
	expect(button('Submit')).toBeInTheDocument();
	await key('R');
	// The confirm takes the actions' place, and Enter can't submit behind it.
	expect(screen.queryByRole('button', { name: 'Submit' })).toBeNull();
	await key('Enter');
	await vi.advanceTimersByTimeAsync(0);
	expect(uploads).toHaveLength(0);
	expect(URL.revokeObjectURL).not.toHaveBeenCalled();
	await fireEvent.click(button('Discard'));
	await vi.advanceTimersByTimeAsync(0);
	expect(confirmBox()).toBeNull();
	expect(screen.queryByRole('button', { name: 'Submit' })).toBeNull();
	expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:take');
	expect(uploads).toHaveLength(0);
});

test('the short take and a failed upload ask before Redo discards', async () => {
	uploadReplies.push(() => json({ error: 'internal' }, 500));
	render(Page);
	await take(8);
	await fireEvent.click(button('Redo'));
	expect(confirmBox()).toBeInTheDocument();
	await fireEvent.click(button('Keep it'));
	await fireEvent.click(button('Submit anyway'));
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByText(/Could not upload the recording/)).toBeInTheDocument();
	await fireEvent.click(button('Redo'));
	expect(confirmBox()).toBeInTheDocument();
	expect(URL.revokeObjectURL).not.toHaveBeenCalled();
	await fireEvent.click(button('Discard'));
	await vi.advanceTimersByTimeAsync(0);
	expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:take');
	expect(screen.queryByText(/Could not upload the recording/)).toBeNull();
});

test('the countdown cancels at once: there is nothing to lose yet', async () => {
	render(Page);
	await fireEvent.click(await screen.findByRole('button', { name: 'Start speaking' }));
	await fireEvent.click(button('Cancel'));
	expect(confirmBox()).toBeNull();
	expect(button('Start speaking')).toBeInTheDocument();
});

// Leaving with an unsent take

test('leaving with an unsent take asks first; Discard then leaves', async () => {
	render(Page);
	await screen.findByRole('button', { name: 'Start speaking' });
	expect(await navigate('/')).toBe(false); // no take yet
	expect(unload()).toBe(false);

	await take(30);
	expect(unload()).toBe(true);
	expect(await navigate('/')).toBe(true);
	expect(confirmBox()).toBeInTheDocument();
	expect(button('Keep it')).toHaveFocus();
	await fireEvent.click(button('Keep it'));
	expect(confirmBox()).toBeNull();
	expect(button('Submit')).toBeInTheDocument();
	expect(goto).not.toHaveBeenCalled();

	expect(await navigate('/history?x=1')).toBe(true);
	await fireEvent.click(button('Discard'));
	await vi.advanceTimersByTimeAsync(0);
	expect(goto).toHaveBeenCalledExactlyOnceWith('/history?x=1');
	expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:take');
	expect(streams).toHaveLength(1); // the mic is not reopened on the way out
	expect(await navigate('/history?x=1')).toBe(false);
	expect(unload()).toBe(false);
});

test('the guards hold while recording, after a failed upload and while uploading, and lift once it is sent', async () => {
	uploadReplies.push(() => json({ error: 'internal' }, 500));
	render(Page);
	await startRecording();
	expect(unload()).toBe(true);
	expect(await navigate('/')).toBe(true);
	expect(FakeMediaRecorder.instances[0].state).toBe('recording');
	await key('Escape');
	await fireEvent.click(button('Stop'));
	await vi.advanceTimersByTimeAsync(0);
	await fireEvent.click(button('Submit anyway'));
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByText(/Could not upload the recording/)).toBeInTheDocument();
	expect(unload()).toBe(true);
	expect(await navigate('/')).toBe(true);
	await key('Escape');

	// The retry's reply is held, so the page sits in uploading: an upload that
	// fails after the speaker leaves would lose the take.
	const release = holdUpload();
	await fireEvent.click(button('Try again'));
	expect(screen.getByText('Uploading…')).toBeInTheDocument();
	expect(unload()).toBe(true);
	expect(await navigate('/')).toBe(true);
	expect(leaveUploadBox()).toBeInTheDocument();
	expect(button('Stay')).toHaveFocus();
	await fireEvent.click(button('Stay'));
	expect(leaveUploadBox()).toBeNull();
	expect(goto).not.toHaveBeenCalled();

	release();
	await vi.advanceTimersByTimeAsync(0);
	expect(goto).toHaveBeenCalledExactlyOnceWith('/sessions/42');
	// The take is sent: nothing holds the way to Feedback, or anywhere else.
	expect(await navigate('/sessions/42')).toBe(false);
	expect(await navigate('/')).toBe(false);
	expect(unload()).toBe(false);
});

test('leaving while uploading says what is at stake; Leave goes, and a late reply is ignored', async () => {
	render(Page);
	await take(30);
	const release = holdUpload();
	await fireEvent.click(button('Submit'));
	expect(await navigate('/history')).toBe(true);
	const box = leaveUploadBox()!;
	expect(box).toHaveTextContent('If it fails after you leave, this take is lost.');
	expect(box).not.toHaveTextContent(/discard/i);
	await fireEvent.click(button('Leave'));
	await vi.advanceTimersByTimeAsync(0);
	expect(goto).toHaveBeenCalledExactlyOnceWith('/history');
	release();
	await vi.advanceTimersByTimeAsync(0);
	expect(goto).toHaveBeenCalledTimes(1); // the session is not opened after leaving
});

test('a sent take goes to Feedback even while the leave confirm is open', async () => {
	render(Page);
	await take(30);
	const release = holdUpload();
	await fireEvent.click(button('Submit'));
	expect(await navigate('/history')).toBe(true);
	expect(leaveUploadBox()).toBeInTheDocument();
	release();
	await vi.advanceTimersByTimeAsync(0);
	expect(goto).toHaveBeenCalledExactlyOnceWith('/sessions/42');
	expect(leaveUploadBox()).toBeNull();
	expect(await navigate('/sessions/42')).toBe(false);
	expect(unload()).toBe(false);
});

test('an upload that fails while the leave confirm is open turns it back into Discard', async () => {
	render(Page);
	await take(30);
	const release = holdUpload(() => json({ error: 'internal' }, 500));
	await fireEvent.click(button('Submit'));
	expect(await navigate('/history')).toBe(true);
	release();
	await vi.advanceTimersByTimeAsync(0);
	expect(leaveUploadBox()).toBeNull();
	expect(confirmBox()).toBeInTheDocument();
	expect(button('Keep it')).toHaveFocus();
	expect(goto).not.toHaveBeenCalled();
});

// Upload failures: a refused take can't be sent again; a lost connection can.

test.each([
	[400, 'audio_required'],
	[413, 'too_large'],
	[415, 'unsupported_type'],
	[400, 'bad_topic'],
	[400, 'bad_parent'],
	[403, 'bad_origin']
])('a %i %s refusal makes Redo the way on, with the reason', async (status, code) => {
	uploadReplies.push(() => json({ error: code }, status));
	render(Page);
	await take(45);
	await fireEvent.click(button('Submit'));
	await vi.advanceTimersByTimeAsync(0);
	expect(announced()).toHaveTextContent('Upload failed');
	expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
	const redo = button('Redo');
	expect(redo).toHaveClass('primary');
	expect(redo).toHaveFocus();
	expect(redo).toHaveAccessibleDescription(/can’t be sent\. Redo records a new take\.$/);
	expect(document.querySelector('main')).not.toHaveTextContent(code);
	await key('Enter'); // nothing to resend
	expect(uploads).toHaveLength(1);

	// Redo still asks before the take goes.
	await fireEvent.click(redo);
	expect(confirmBox()).toBeInTheDocument();
	await fireEvent.click(button('Keep it'));
	expect(button('Redo')).toHaveFocus();
	await fireEvent.click(button('Redo'));
	await fireEvent.click(button('Discard'));
	await vi.advanceTimersByTimeAsync(0);
	expect(button('Start speaking')).toBeInTheDocument();
	expect(uploads).toHaveLength(1);
});

test.each([
	[
		'a lost connection',
		() => Promise.reject(new TypeError('Failed to fetch')),
		/could not be reached/
	],
	['a 503', () => Promise.resolve(json({ error: 'internal' }, 503)), /the server hit an error/]
])('%s keeps Try again as the way on', async (_, reply, copy) => {
	render(Page);
	await take(45);
	fetch.mockImplementationOnce(async (_url: string, init?: RequestInit) => {
		uploads.push(init?.body as FormData);
		return reply();
	});
	await fireEvent.click(button('Submit'));
	await vi.advanceTimersByTimeAsync(0);
	const again = button('Try again');
	expect(again).toHaveClass('primary');
	expect(again).toHaveFocus();
	expect(again).toHaveAccessibleDescription(copy);
	expect(button('Redo')).not.toHaveClass('primary');
	await fireEvent.click(again);
	await vi.advanceTimersByTimeAsync(0);
	expect(uploads).toHaveLength(2);
	expect(goto).toHaveBeenCalledExactlyOnceWith('/sessions/42');
});

test('focus follows the confirm when it changes kind, and a navigation with no target is not held', async () => {
	render(Page);
	await take(30);
	await key('r');
	expect(button('Keep it')).toHaveFocus();
	button('Discard').focus(); // a deliberate Tab to Discard
	expect(await navigate('/history')).toBe(true); // redo confirm becomes a leave confirm
	expect(button('Keep it')).toHaveFocus();
	await fireEvent.click(button('Keep it'));
	expect(screen.getByRole('link', { name: 'Back to today' })).toHaveFocus();

	// Somewhere SvelteKit can't name (to: null): let it go rather than strand the speaker.
	const cancel = vi.fn();
	guards.forEach((fn) => fn({ type: 'link', to: null, willUnload: true, cancel }));
	await tick();
	expect(cancel).not.toHaveBeenCalled();
	expect(confirmBox()).toBeNull();
});

test('a recorder that throws on start goes back to ready and says so', async () => {
	FakeMediaRecorder.startThrows = true;
	render(Page);
	await startRecordingRaw();
	expect(screen.queryByText('Recording', { selector: '.live' })).toBeNull();
	expect(screen.getByText('The recording could not start.')).toBeInTheDocument();
	expect(button('Start speaking')).toBeInTheDocument();
	expect(unload()).toBe(false);
	FakeMediaRecorder.startThrows = false;
	await vi.advanceTimersByTimeAsync(0);
	await startRecording();
});

// Focus and announcements (WCAG 2.4.3, 4.1.3)

test('each phase change moves focus to its primary control and is announced once', async () => {
	uploadReplies.push(() => json({ error: 'internal' }, 500));
	let release!: () => void;
	render(Page);
	const start = await screen.findByRole('button', { name: 'Start speaking' });
	const status = announced();
	expect(status).toHaveAttribute('role', 'status');
	expect(status).toHaveTextContent('');
	expect(start).not.toHaveFocus(); // the first load leaves focus alone

	await fireEvent.click(start);
	expect(button('Cancel')).toHaveFocus();
	expect(status).toHaveTextContent('Recording starts in 3 seconds');
	// The count itself is not live: the countdown is announced once, at the start.
	expect(document.querySelector('[aria-live="assertive"]')).toBeNull();
	await vi.advanceTimersByTimeAsync(1500);
	expect(status).toHaveTextContent('Recording starts in 3 seconds');

	await vi.advanceTimersByTimeAsync(1600);
	expect(button('Stop')).toHaveFocus();
	expect(status).toHaveTextContent(/^Recording$/);
	await vi.advanceTimersByTimeAsync(5000);
	await fireEvent.click(button('Stop'));
	await vi.advanceTimersByTimeAsync(0);
	expect(button('Submit anyway')).toHaveFocus();
	expect(status).toHaveTextContent('Too short');
	expect(button('Submit anyway')).toHaveAccessibleDescription(
		'This take is 0:05, under the 0:20 the analysis needs for useful feedback.'
	);

	await fireEvent.click(button('Submit anyway'));
	await vi.advanceTimersByTimeAsync(0);
	expect(button('Try again')).toHaveFocus();
	expect(status).toHaveTextContent('Upload failed');
	expect(button('Try again')).toHaveAccessibleDescription(
		'Could not upload the recording: the server hit an error. The take is kept.'
	);

	const held = new Promise<void>((r) => (release = r));
	fetch.mockImplementationOnce(async () => {
		await held;
		return json({ id: 42 }, 201);
	});
	await fireEvent.click(button('Try again'));
	expect(screen.getByText('Uploading…')).toHaveFocus();
	expect(status).toHaveTextContent('Uploading');
	release();
	await vi.advanceTimersByTimeAsync(0);
});

test('review is announced with its length and focuses Submit; a discard focuses Start speaking', async () => {
	render(Page);
	await take(102);
	expect(button('Submit')).toHaveFocus();
	expect(announced()).toHaveTextContent('Recording stopped, 1:42');
	await key('r');
	await key('r');
	await vi.advanceTimersByTimeAsync(0);
	expect(button('Start speaking')).toHaveFocus();
});

test('prep focuses the notes, from Prep first and from a ?prep=1 load', async () => {
	render(Page);
	await fireEvent.click(await screen.findByRole('button', { name: 'Prep first (1:00)' }));
	expect(screen.getByRole('textbox', { name: /Notes/ })).toHaveFocus();
});

test('a ?prep=1 load starts with the notes focused', async () => {
	page.url = new URL('http://127.0.0.1/record?prep=1');
	render(Page);
	expect(await screen.findByRole('textbox', { name: /Notes/ })).toHaveFocus();
});

test('the start hint names the action', async () => {
	render(Page);
	await screen.findByRole('button', { name: 'Start speaking' });
	expect(
		screen.getByText((_, el) => el?.textContent === 'Space to start speaking' && el.tagName === 'P')
	).toBeInTheDocument();
});

test('the silence notice shows only while the mic is live, never after Stop', async () => {
	render(Page);
	await startRecording();
	FakeAudioContext.level = 0;
	await vi.advanceTimersByTimeAsync(25_000);
	expect(screen.getByText('No sound from the microphone for 3 seconds')).toBeInTheDocument();
	await fireEvent.click(button('Stop'));
	await vi.advanceTimersByTimeAsync(0);
	await vi.advanceTimersByTimeAsync(3500);
	expect(button('Submit')).toBeInTheDocument();
	expect(screen.queryByText('No sound from the microphone for 3 seconds')).toBeNull();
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
	expect(screen.getByText('Recording', { selector: '.live' })).toBeInTheDocument();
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
	expect(screen.getByText('Recording', { selector: '.live' })).toBeInTheDocument();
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
	expect(screen.queryByRole('button', { name: 'Start speaking' })).toBeNull();
	settingsFail = false;
	await fireEvent.click(button('Try again'));
	expect(await screen.findByRole('button', { name: 'Start speaking' })).toBeInTheDocument();
});

test('a missing parent session says which load failed', async () => {
	page.url = new URL('http://127.0.0.1/record?parent=99');
	render(Page);
	expect(
		await screen.findByText('Could not load the session to try again: not_found')
	).toBeInTheDocument();
});

// The health gate (spec §9, Decision 2)

test('recording waits for health: Start and Space do nothing until the model is ready', async () => {
	health = downloading;
	render(Page);
	expect(await screen.findByText('downloading 42%')).toBeInTheDocument();
	expect(screen.getByRole('region', { name: 'Health' })).toBeInTheDocument();
	expect(screen.getByText('Recording is off until these checks pass.')).toBeInTheDocument();
	expect(button('Start speaking')).toBeDisabled();
	expect(button('Prep first (1:00)')).toBeDisabled();
	await key(' ');
	await vi.advanceTimersByTimeAsync(4000);
	expect(screen.queryByText('Recording', { selector: '.live' })).toBeNull();
	expect(FakeMediaRecorder.instances).toHaveLength(0);

	health = allGood;
	await vi.advanceTimersByTimeAsync(3000);
	expect(screen.queryByRole('region', { name: 'Health' })).toBeNull();
	expect(button('Start speaking')).toBeEnabled();
	await key(' ');
	await vi.advanceTimersByTimeAsync(3100);
	expect(screen.getByText('Recording', { selector: '.live' })).toBeInTheDocument();
});

test('a health change never interrupts a take', async () => {
	render(Page);
	await startRecording();
	health = downloading;
	await fireEvent.click(document.body); // nothing re-checks health from here but the poll
	await vi.advanceTimersByTimeAsync(30_000);
	expect(screen.getByText('Recording', { selector: '.live' })).toBeInTheDocument();
	expect(screen.queryByRole('region', { name: 'Health' })).toBeNull();
	await fireEvent.click(button('Stop'));
	await vi.advanceTimersByTimeAsync(0);
	expect(button('Submit')).toBeInTheDocument();
});

test('prep that runs out while recording is off goes back to ready', async () => {
	health = downloading;
	page.url = new URL('http://127.0.0.1/record?prep=1');
	render(Page);
	await screen.findByRole('textbox', { name: /Notes/ });
	expect(button('Start speaking')).toBeDisabled();
	await vi.advanceTimersByTimeAsync(64_000);
	expect(screen.queryByText('Recording', { selector: '.live' })).toBeNull();
	expect(button('Start speaking')).toBeDisabled();
});

// The microphone going away mid-take

test('a mic lost mid-take keeps what was captured and goes to review', async () => {
	render(Page);
	await startRecording();
	await vi.advanceTimersByTimeAsync(40_000);
	streams[0].tracks[0].end();
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByText('The microphone stopped during the recording.')).toBeInTheDocument();
	expect(screen.queryByText('Recording', { selector: '.live' })).toBeNull();
	expect(document.querySelector('audio')).toHaveAttribute('src', 'blob:take');
	await fireEvent.click(button('Submit'));
	await vi.advanceTimersByTimeAsync(0);
	expect(await (uploads[0].get('audio') as File).text()).toBe('take-bytes');
	expect(goto).toHaveBeenCalledExactlyOnceWith('/sessions/42');
});

test('a mic lost under the short-take limit offers Submit anyway', async () => {
	render(Page);
	await startRecording();
	await vi.advanceTimersByTimeAsync(8_000);
	streams[0].tracks[0].end();
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByText('The microphone stopped during the recording.')).toBeInTheDocument();
	expect(
		screen.getByText('This take is 0:08, under the 0:20 the analysis needs for useful feedback.')
	).toBeInTheDocument();
	expect(screen.queryByRole('button', { name: 'Submit' })).toBeNull();
	await fireEvent.click(button('Submit anyway'));
	await vi.advanceTimersByTimeAsync(0);
	expect(await (uploads[0].get('audio') as File).text()).toBe('take-bytes');
	expect(goto).toHaveBeenCalledExactlyOnceWith('/sessions/42');
});

test('a mic lost before anything came through goes back to ready, and the mic can be retried', async () => {
	FakeMediaRecorder.bytes = '';
	render(Page);
	await startRecording();
	await vi.advanceTimersByTimeAsync(5_000);
	FakeMediaRecorder.instances[0].fail();
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByText('The microphone stopped during the recording.')).toBeInTheDocument();
	expect(button('Start speaking')).toBeDisabled();
	expect(document.querySelector('audio')).toBeNull();
	await fireEvent.click(button('Try the microphone again'));
	await vi.advanceTimersByTimeAsync(0);
	expect(button('Start speaking')).toBeEnabled();
	expect(screen.queryByText('The microphone stopped during the recording.')).toBeNull();
	expect(streams).toHaveLength(2);
});

test('a mic lost while waiting to start says so', async () => {
	render(Page);
	await screen.findByRole('button', { name: 'Start speaking' });
	streams[0].tracks[0].end();
	await vi.advanceTimersByTimeAsync(0);
	expect(screen.getByText('The microphone stopped.')).toBeInTheDocument();
	expect(button('Start speaking')).toBeDisabled();
});

// Autoplay: a context that starts suspended

test('a suspended audio context resumes on the first click, and the ring goes live', async () => {
	FakeAudioContext.startState = 'suspended';
	FakeAudioContext.gesture = false;
	render(Page);
	await screen.findByRole('button', { name: 'Start speaking' });
	await vi.advanceTimersByTimeAsync(200);
	const ring = screen.getByRole('meter', { name: 'Microphone level' });
	expect(ring).toHaveAttribute('aria-valuenow', '0');
	FakeAudioContext.level = 0;
	await vi.advanceTimersByTimeAsync(4000);
	expect(screen.queryByText('No sound from the microphone for 3 seconds')).toBeNull();

	FakeAudioContext.gesture = true; // the click is the gesture
	FakeAudioContext.level = 0.2;
	await fireEvent.click(document.body);
	await vi.advanceTimersByTimeAsync(100);
	expect(FakeAudioContext.instances[0].state).toBe('running');
	expect(Number(ring.getAttribute('aria-valuenow'))).toBeGreaterThan(0);
});

test('a key press resumes a suspended context too', async () => {
	FakeAudioContext.startState = 'suspended';
	FakeAudioContext.gesture = false;
	render(Page);
	await screen.findByRole('button', { name: 'Start speaking' });
	FakeAudioContext.gesture = true;
	await key('Shift');
	expect(FakeAudioContext.instances[0].state).toBe('running');
});
