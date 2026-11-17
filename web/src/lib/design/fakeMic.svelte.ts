// A fake microphone for the design mocks: an oscillating level and a running
// clock. Under prefers-reduced-motion the level holds still and the clock
// ticks once a second, so nothing animates continuously.

export const MAX_S = 180;
export const TARGET_S = 120;
export const MARKS_S = [60, 120];

export class FakeMic {
	level = $state(0.5);
	elapsed = $state(74);
	reduced = $state(false);

	#raf = 0;
	#tick: ReturnType<typeof setInterval> | undefined;
	#mq: MediaQueryList | null = null;
	#last = 0;

	#onChange = () => {
		this.stop();
		this.start();
	};

	start() {
		this.#mq ??= window.matchMedia('(prefers-reduced-motion: reduce)');
		this.#mq.addEventListener('change', this.#onChange);
		this.reduced = this.#mq.matches;
		if (this.reduced) {
			this.level = 0.55;
			this.#tick = setInterval(() => this.#advance(1), 1000);
			return;
		}
		this.#last = performance.now();
		const frame = (now: number) => {
			const dt = (now - this.#last) / 1000;
			this.#last = now;
			const t = now / 1000;
			// Two slow waves and a fast flutter read like speech with breaths.
			const v =
				0.42 + 0.24 * Math.sin(t * 1.7) + 0.16 * Math.sin(t * 4.3 + 1) + 0.08 * Math.sin(t * 11.1);
			this.level = Math.min(1, Math.max(0.04, v));
			this.#advance(dt);
			this.#raf = requestAnimationFrame(frame);
		};
		this.#raf = requestAnimationFrame(frame);
	}

	#advance(dt: number) {
		this.elapsed = (this.elapsed + dt) % MAX_S;
	}

	stop() {
		cancelAnimationFrame(this.#raf);
		clearInterval(this.#tick);
		this.#mq?.removeEventListener('change', this.#onChange);
	}
}

/** A point on a circle, with 0 at twelve o'clock, going clockwise. */
export function polar(cx: number, cy: number, r: number, frac: number) {
	const a = frac * 2 * Math.PI - Math.PI / 2;
	return { x: cx + r * Math.cos(a), y: cy + r * Math.sin(a) };
}
