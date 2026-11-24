// Fake media classes for tests: a microphone, a MediaRecorder and an AudioContext
// whose analyser reads whatever `FakeAudioContext.level` says.

export class FakeTrack {
	stopped = false;
	private listeners: (() => void)[] = [];
	stop() {
		this.stopped = true; // like the real one, stop() fires no 'ended'
	}
	addEventListener(type: string, fn: () => void) {
		if (type === 'ended') this.listeners.push(fn);
	}
	/** The device went away. */
	end() {
		this.stopped = true;
		this.listeners.forEach((fn) => fn());
	}
}

export class FakeStream {
	tracks = [new FakeTrack()];
	getTracks() {
		return this.tracks;
	}
}

export class FakeMediaRecorder {
	static supported = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'];
	/** Overrides the mime type the recorder reports (Safari reports audio/mp4; some report ''). */
	static reportType: string | null = null;
	static instances: FakeMediaRecorder[] = [];
	/** What a take holds; '' gives an empty take. */
	static bytes = 'take-bytes';
	/** Makes start() throw, as a recorder that can't use the stream does. */
	static startThrows = false;
	static isTypeSupported(t: string) {
		return FakeMediaRecorder.supported.includes(t);
	}
	state: 'inactive' | 'recording' = 'inactive';
	mimeType: string;
	ondataavailable: ((e: { data: Blob }) => void) | null = null;
	onstop: (() => void) | null = null;
	onerror: (() => void) | null = null;
	constructor(
		readonly stream: unknown,
		readonly options?: { mimeType?: string }
	) {
		this.mimeType = FakeMediaRecorder.reportType ?? options?.mimeType ?? '';
		FakeMediaRecorder.instances.push(this);
		// A real recorder stops itself when its input ends.
		for (const t of (stream as FakeStream).tracks ?? []) {
			t.addEventListener('ended', () => {
				if (this.state === 'recording') this.stop();
			});
		}
	}
	/** A recorder error: the browser reports it and stops. */
	fail() {
		this.onerror?.();
		if (this.state === 'recording') this.stop();
	}
	start() {
		if (FakeMediaRecorder.startThrows) throw new DOMException('no', 'NotSupportedError');
		this.state = 'recording';
	}
	stop() {
		if (this.state === 'inactive') throw new DOMException('not recording', 'InvalidStateError');
		this.state = 'inactive';
		queueMicrotask(() => {
			this.ondataavailable?.({
				data: new Blob([FakeMediaRecorder.bytes], { type: this.mimeType })
			});
			this.onstop?.();
		});
	}
	static reset() {
		FakeMediaRecorder.supported = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'];
		FakeMediaRecorder.reportType = null;
		FakeMediaRecorder.instances = [];
		FakeMediaRecorder.bytes = 'take-bytes';
		FakeMediaRecorder.startThrows = false;
	}
}

export class FakeAudioContext {
	static level = 0.2;
	static instances: FakeAudioContext[] = [];
	/** 'suspended' is Chrome on a visit with no user gesture yet. */
	static startState: 'running' | 'suspended' = 'running';
	/** Whether resume() works yet, i.e. the page has had a gesture. */
	static gesture = true;
	state: 'running' | 'suspended' | 'closed' = FakeAudioContext.startState;
	resumes = 0;
	constructor() {
		FakeAudioContext.instances.push(this);
	}
	createMediaStreamSource() {
		return { connect() {}, disconnect() {} };
	}
	createAnalyser() {
		return {
			fftSize: 2048,
			getFloatTimeDomainData(arr: Float32Array) {
				// A square wave at ±level has an RMS of exactly `level`.
				for (let i = 0; i < arr.length; i++)
					arr[i] = i % 2 ? FakeAudioContext.level : -FakeAudioContext.level;
			}
		};
	}
	async resume() {
		this.resumes++;
		if (this.state !== 'closed' && FakeAudioContext.gesture) this.state = 'running';
	}
	async close() {
		this.state = 'closed';
	}
	static reset() {
		FakeAudioContext.level = 0.2;
		FakeAudioContext.instances = [];
		FakeAudioContext.startState = 'running';
		FakeAudioContext.gesture = true;
	}
}
