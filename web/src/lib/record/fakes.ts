// Fake media classes for tests: a microphone, a MediaRecorder and an AudioContext
// whose analyser reads whatever `FakeAudioContext.level` says.

export class FakeTrack {
	stopped = false;
	stop() {
		this.stopped = true;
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
	static isTypeSupported(t: string) {
		return FakeMediaRecorder.supported.includes(t);
	}
	state: 'inactive' | 'recording' = 'inactive';
	mimeType: string;
	ondataavailable: ((e: { data: Blob }) => void) | null = null;
	onstop: (() => void) | null = null;
	constructor(
		readonly stream: unknown,
		readonly options?: { mimeType?: string }
	) {
		this.mimeType = FakeMediaRecorder.reportType ?? options?.mimeType ?? '';
		FakeMediaRecorder.instances.push(this);
	}
	start() {
		this.state = 'recording';
	}
	stop() {
		if (this.state === 'inactive') throw new DOMException('not recording', 'InvalidStateError');
		this.state = 'inactive';
		queueMicrotask(() => {
			this.ondataavailable?.({ data: new Blob(['take-bytes'], { type: this.mimeType }) });
			this.onstop?.();
		});
	}
	static reset() {
		FakeMediaRecorder.supported = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'];
		FakeMediaRecorder.reportType = null;
		FakeMediaRecorder.instances = [];
	}
}

export class FakeAudioContext {
	static level = 0.2;
	static instances: FakeAudioContext[] = [];
	state: 'running' | 'suspended' | 'closed' = 'running';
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
		if (this.state !== 'closed') this.state = 'running';
	}
	async close() {
		this.state = 'closed';
	}
	static reset() {
		FakeAudioContext.level = 0.2;
		FakeAudioContext.instances = [];
	}
}
