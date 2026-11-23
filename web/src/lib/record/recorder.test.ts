import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { FakeAudioContext, FakeMediaRecorder, FakeStream } from './fakes.ts';
import { createRecorder, MIC_ENDED, pickMimeType, type RecorderEnv } from './recorder.svelte.ts';

let clock = 0;
let streams: FakeStream[] = [];

function env(over: Partial<RecorderEnv> = {}): RecorderEnv {
	return {
		getUserMedia: vi.fn(async () => {
			const s = new FakeStream();
			streams.push(s);
			return s as unknown as MediaStream;
		}),
		MediaRecorder: FakeMediaRecorder as unknown as typeof MediaRecorder,
		AudioContext: FakeAudioContext as unknown as typeof AudioContext,
		now: () => clock,
		...over
	};
}

/** Moves both the fake clock and the sampling timer on. */
async function advance(ms: number) {
	for (let t = 0; t < ms; t += 50) {
		clock += 50;
		await vi.advanceTimersByTimeAsync(50);
	}
}

beforeEach(() => {
	vi.useFakeTimers();
	clock = 0;
	streams = [];
	FakeMediaRecorder.reset();
	FakeAudioContext.reset();
});

afterEach(() => {
	vi.useRealTimers();
	vi.unstubAllGlobals();
});

test('blocked on NotAllowedError', async () => {
	const rec = createRecorder(
		env({
			getUserMedia: vi.fn(async () => {
				throw new DOMException('denied', 'NotAllowedError');
			})
		})
	);
	expect(rec.mic).toBe('idle');
	const opening = rec.open();
	expect(rec.mic).toBe('requesting');
	await opening;
	expect(rec.mic).toBe('blocked');
});

test('other getUserMedia failures are an error, not blocked', async () => {
	const rec = createRecorder(
		env({
			getUserMedia: vi.fn(async () => {
				throw new DOMException('no device', 'NotFoundError');
			})
		})
	);
	await rec.open();
	expect(rec.mic).toBe('error');
	expect(rec.error).toBe('NotFoundError');
});

test('unsupported without MediaRecorder', async () => {
	const e = env({ MediaRecorder: undefined });
	const rec = createRecorder(e);
	await rec.open();
	expect(rec.mic).toBe('unsupported');
	expect(e.getUserMedia).not.toHaveBeenCalled(); // no permission prompt for nothing
});

test('the default env reads globals when opening, and no mediaDevices is unsupported', async () => {
	vi.stubGlobal('MediaRecorder', FakeMediaRecorder);
	vi.stubGlobal('AudioContext', FakeAudioContext);
	vi.stubGlobal('navigator', {}); // an insecure origin has no navigator.mediaDevices
	const rec = createRecorder();
	await rec.open();
	expect(rec.mic).toBe('unsupported');

	const getUserMedia = vi.fn(async () => new FakeStream());
	vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
	await rec.open();
	expect(rec.mic).toBe('ready');
	expect(getUserMedia).toHaveBeenCalledOnce();
	rec.close();
});

test('pickMimeType prefers webm opus then mp4', () => {
	const only =
		(...types: string[]) =>
		(t: string) =>
			types.includes(t);
	expect(pickMimeType(only('audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'))).toBe(
		'audio/webm;codecs=opus'
	);
	expect(pickMimeType(only('audio/mp4', 'audio/ogg;codecs=opus'))).toBe('audio/mp4');
	expect(pickMimeType(only('audio/ogg;codecs=opus'))).toBe('audio/ogg;codecs=opus');
	expect(pickMimeType(only())).toBeUndefined();
});

test('level is the RMS of the input, live from open()', async () => {
	const rec = createRecorder(env());
	await rec.open();
	expect(rec.mic).toBe('ready');
	await advance(100);
	expect(rec.level).toBeCloseTo(0.2);
	FakeAudioContext.level = 0.05;
	await advance(100);
	expect(rec.level).toBeCloseTo(0.05);
	rec.close();
});

test('silentFor grows on zero level', async () => {
	const rec = createRecorder(env());
	await rec.open();
	await advance(200);
	expect(rec.silentFor).toBe(0);
	FakeAudioContext.level = 0;
	await advance(1000);
	expect(rec.silentFor).toBeGreaterThanOrEqual(0.9);
	await advance(2500);
	expect(rec.silentFor).toBeGreaterThanOrEqual(3);
	expect(rec.level).toBe(0);
	FakeAudioContext.level = 0.1;
	await advance(100);
	expect(rec.silentFor).toBe(0);
	rec.close();
});

test('start and stop give a blob in the recorder type, or the chunk type, or none', async () => {
	const rec = createRecorder(env());
	await rec.open();
	rec.start();
	expect(FakeMediaRecorder.instances[0].options).toEqual({ mimeType: 'audio/webm;codecs=opus' });
	let blob = await rec.stop();
	expect(blob.type).toBe('audio/webm;codecs=opus');
	expect(await blob.text()).toBe('take-bytes');

	// Safari: only mp4.
	FakeMediaRecorder.supported = ['audio/mp4'];
	rec.start();
	blob = await rec.stop();
	expect(blob.type).toBe('audio/mp4');

	// A browser that reports no type at all.
	FakeMediaRecorder.supported = [];
	FakeMediaRecorder.reportType = '';
	rec.start();
	expect(FakeMediaRecorder.instances[2].options).toBeUndefined();
	blob = await rec.stop();
	expect(blob.type).toBe('');
	expect(blob.size).toBeGreaterThan(0);
	rec.close();
});

test('stop without a take does not throw', async () => {
	const rec = createRecorder(env());
	await rec.open();
	const blob = await rec.stop();
	expect(blob.size).toBe(0);
	rec.close();
});

test('close releases the tracks and the audio context, and open again works', async () => {
	const rec = createRecorder(env());
	await rec.open();
	rec.close();
	expect(streams[0].tracks[0].stopped).toBe(true);
	expect(FakeAudioContext.instances[0].state).toBe('closed');
	expect(rec.mic).toBe('idle');
	expect(rec.level).toBe(0);
	await rec.open();
	expect(rec.mic).toBe('ready');
	expect(streams).toHaveLength(2);
	rec.close();
});

test('close while the permission prompt is open releases the stream when it arrives', async () => {
	let grant!: (s: MediaStream) => void;
	const rec = createRecorder(
		env({ getUserMedia: () => new Promise<MediaStream>((r) => (grant = r)) })
	);
	const opening = rec.open();
	rec.close();
	const late = new FakeStream();
	grant(late as unknown as MediaStream);
	await opening;
	expect(late.tracks[0].stopped).toBe(true);
	expect(rec.mic).toBe('idle');
});

test('the track ending mid-take keeps the take and reports the loss once', async () => {
	const onlost = vi.fn();
	const rec = createRecorder(env(), { onlost });
	await rec.open();
	rec.start();
	streams[0].tracks[0].end();
	expect(onlost).toHaveBeenCalledOnce();
	expect(rec.mic).toBe('error');
	expect(rec.error).toBe(MIC_ENDED);
	expect(FakeAudioContext.instances[0].state).toBe('closed');
	await vi.advanceTimersByTimeAsync(0); // the recorder stops itself
	const blob = await rec.stop();
	expect(await blob.text()).toBe('take-bytes');
	expect(blob.type).toBe('audio/webm;codecs=opus');
	rec.close();
	expect(onlost).toHaveBeenCalledOnce();
});

test('a recorder error is a loss too, and an empty take stays empty', async () => {
	FakeMediaRecorder.bytes = '';
	const onlost = vi.fn();
	const rec = createRecorder(env(), { onlost });
	await rec.open();
	rec.start();
	FakeMediaRecorder.instances[0].fail();
	expect(onlost).toHaveBeenCalledOnce();
	expect(rec.mic).toBe('error');
	expect((await rec.stop()).size).toBe(0);
});

test('close() is not a loss', async () => {
	const onlost = vi.fn();
	const rec = createRecorder(env(), { onlost });
	await rec.open();
	rec.start();
	rec.close();
	streams[0].tracks[0].end();
	expect(onlost).not.toHaveBeenCalled();
	expect(rec.mic).toBe('idle');
});

test('a suspended context is not silence, and resume() on a user action starts it', async () => {
	FakeAudioContext.startState = 'suspended';
	FakeAudioContext.gesture = false;
	FakeAudioContext.level = 0;
	const rec = createRecorder(env());
	await rec.open();
	expect(rec.mic).toBe('ready');
	await advance(4000);
	expect(rec.silentFor).toBe(0);
	rec.resume(); // no gesture yet: stays suspended
	expect(FakeAudioContext.instances[0].state).toBe('suspended');
	FakeAudioContext.gesture = true;
	FakeAudioContext.level = 0.2;
	rec.resume();
	await advance(100);
	expect(FakeAudioContext.instances[0].state).toBe('running');
	expect(rec.level).toBeCloseTo(0.2);
	rec.close();
});
