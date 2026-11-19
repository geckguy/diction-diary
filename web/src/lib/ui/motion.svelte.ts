// Tracks prefers-reduced-motion for components that animate from script.
// CSS motion is handled by the --dur-* tokens, which drop to 0ms under reduce.

const QUERY = '(prefers-reduced-motion: reduce)';

/** Call from a component's script; `reduced` stays current while it is mounted. */
export function reducedMotion() {
	const state = $state({ reduced: false });
	$effect(() => {
		if (typeof window.matchMedia !== 'function') return;
		const mq = window.matchMedia(QUERY);
		state.reduced = mq.matches;
		const on = () => (state.reduced = mq.matches);
		mq.addEventListener?.('change', on);
		return () => mq.removeEventListener?.('change', on);
	});
	return state;
}

/** The same check, once, for code outside components. */
export function prefersReducedMotion(): boolean {
	return typeof window.matchMedia === 'function' && window.matchMedia(QUERY).matches;
}

/** A point on a circle, 0 at twelve o'clock, clockwise; `frac` is in turns. */
export function polar(cx: number, cy: number, r: number, frac: number) {
	const a = frac * 2 * Math.PI - Math.PI / 2;
	return { x: cx + r * Math.cos(a), y: cy + r * Math.sin(a) };
}
