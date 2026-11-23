// The microphone: permission, a live level, and takes as Blobs. Everything that
// touches the platform goes through RecorderEnv, so tests run without a browser.
// No effects here: the page that creates a recorder calls close() when it is done.

export type MicState = 'idle' | 'requesting' | 'ready' | 'blocked' | 'unsupported' | 'error';

export type RecorderEnv = {
	getUserMedia: (c: MediaStreamConstraints) => Promise<MediaStream>;
	MediaRecorder: typeof MediaRecorder | undefined;
	AudioContext: typeof AudioContext;
	now: () => number;
};

/** Containers in order of preference; Safari records only audio/mp4. */
const MIME_TYPES = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'];

export function pickMimeType(isSupported: (t: string) => boolean): string | undefined {
	return MIME_TYPES.find((t) => isSupported(t));
}

/** How often the level is read. */
const SAMPLE_MS = 50;
/** An RMS below this counts as no sound (about -54 dBFS). */
const SILENT_RMS = 0.002;

/** The error's name (DOMException's may not be an `Error` across realms). */
const nameOf = (err: unknown): string =>
	typeof (err as { name?: unknown })?.name === 'string'
		? (err as { name: string }).name
		: String(err);

/** The browser's media, read when the mic opens; null when it cannot be used here. */
function browserEnv(): RecorderEnv | null {
	const g = globalThis as typeof globalThis & { webkitAudioContext?: typeof AudioContext };
	const media = g.navigator?.mediaDevices;
	const Ctx = g.AudioContext ?? g.webkitAudioContext;
	if (!media?.getUserMedia || !Ctx) return null;
	return {
		getUserMedia: (c) => media.getUserMedia(c),
		MediaRecorder: g.MediaRecorder,
		AudioContext: Ctx,
		now: () => performance.now()
	};
}

export function createRecorder(env?: RecorderEnv) {
	let mic = $state<MicState>('idle');
	let level = $state(0);
	let silentFor = $state(0);
	/** The DOMException name when `mic` is 'error'. */
	let error = $state<string | null>(null);

	let stream: MediaStream | null = null;
	let ctx: AudioContext | null = null;
	let timer: ReturnType<typeof setInterval> | undefined;
	let recorder: MediaRecorder | null = null;
	/** Bumped by close(), so an open() still waiting on permission knows to let go. */
	let generation = 0;

	function release() {
		clearInterval(timer);
		timer = undefined;
		if (recorder && recorder.state !== 'inactive') {
			try {
				recorder.stop();
			} catch {
				// already stopping
			}
		}
		recorder = null;
		stream?.getTracks().forEach((t) => t.stop());
		stream = null;
		ctx?.close().catch(() => {});
		ctx = null;
		level = 0;
		silentFor = 0;
	}

	function meter(e: RecorderEnv, source: MediaStream) {
		const c = new e.AudioContext();
		ctx = c;
		const analyser = c.createAnalyser();
		analyser.fftSize = 2048;
		c.createMediaStreamSource(source).connect(analyser);
		const buf = new Float32Array(analyser.fftSize);
		let quietSince: number | null = null;
		timer = setInterval(() => {
			// A suspended context reads zeros: that is not the microphone's silence.
			if (c.state !== 'running') return;
			analyser.getFloatTimeDomainData(buf);
			let sum = 0;
			for (const v of buf) sum += v * v;
			level = Math.min(1, Math.sqrt(sum / buf.length));
			const t = e.now();
			if (level < SILENT_RMS) {
				quietSince ??= t;
				silentFor = (t - quietSince) / 1000;
			} else {
				quietSince = null;
				silentFor = 0;
			}
		}, SAMPLE_MS);
		// Autoplay rules can start a context suspended until the page has a gesture.
		c.resume?.().catch(() => {});
	}

	return {
		get mic() {
			return mic;
		},
		/** RMS of the input, 0 to 1. */
		get level() {
			return level;
		},
		/** Seconds the input has been silent, 0 while there is sound. */
		get silentFor() {
			return silentFor;
		},
		get error() {
			return error;
		},

		/** Asks for the microphone and starts metering. Safe to call again after close(). */
		async open(): Promise<void> {
			release();
			const gen = ++generation;
			error = null;
			const e = env ?? browserEnv();
			if (!e || !e.MediaRecorder) {
				mic = 'unsupported';
				return;
			}
			mic = 'requesting';
			let s: MediaStream;
			try {
				s = await e.getUserMedia({ audio: true });
			} catch (err) {
				if (gen !== generation) return;
				const name = nameOf(err);
				mic = name === 'NotAllowedError' || name === 'SecurityError' ? 'blocked' : 'error';
				error = mic === 'error' ? name : null;
				return;
			}
			if (gen !== generation) {
				s.getTracks().forEach((t) => t.stop());
				return;
			}
			stream = s;
			try {
				meter(e, s);
			} catch (err) {
				release();
				mic = 'error';
				error = nameOf(err);
				return;
			}
			mic = 'ready';
		},

		/** Starts a take. Needs `mic` to be 'ready'. */
		start(): void {
			const e = env ?? browserEnv();
			if (!stream || !e?.MediaRecorder) return;
			const MR = e.MediaRecorder;
			const mimeType = pickMimeType((t) => MR.isTypeSupported(t));
			recorder = mimeType ? new MR(stream, { mimeType }) : new MR(stream);
			const chunks: Blob[] = [];
			recorder.ondataavailable = (ev) => {
				if (ev.data.size > 0) chunks.push(ev.data);
			};
			(recorder as MediaRecorder & { chunks?: Blob[] }).chunks = chunks;
			recorder.start(1000);
			ctx?.resume?.().catch(() => {});
		},

		/** Ends the take. The Blob carries the type the browser reports, which may be ''. */
		stop(): Promise<Blob> {
			const r = recorder as (MediaRecorder & { chunks?: Blob[] }) | null;
			recorder = null;
			if (!r || r.state === 'inactive') return Promise.resolve(new Blob([]));
			const chunks = r.chunks ?? [];
			return new Promise((resolve) => {
				r.onstop = () => resolve(new Blob(chunks, { type: r.mimeType || chunks[0]?.type || '' }));
				r.stop();
			});
		},

		/** Releases the microphone and the audio context. */
		close(): void {
			generation++;
			release();
			mic = 'idle';
			error = null;
		}
	};
}

export type Recorder = ReturnType<typeof createRecorder>;
