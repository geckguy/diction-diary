// Tracks prefers-reduced-motion for components that animate from script.
// CSS motion is handled by the --dur-* tokens, which drop to 0ms under reduce.

import { mediaQuery } from './media.svelte.ts';

/** Call from a component's script; `reduced` stays current while it is mounted. */
export function reducedMotion() {
	const mq = mediaQuery('(prefers-reduced-motion: reduce)');
	return {
		get reduced() {
			return mq.matches;
		}
	};
}

/** A point on a circle, 0 at twelve o'clock, clockwise; `frac` is in turns. */
export function polar(cx: number, cy: number, r: number, frac: number) {
	const a = frac * 2 * Math.PI - Math.PI / 2;
	return { x: cx + r * Math.cos(a), y: cy + r * Math.sin(a) };
}
