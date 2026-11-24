// Tracks a CSS media query for components that change what they render, not
// just how it looks. Without matchMedia (tests, old engines) it never matches.

/** Call from a component's script; `matches` stays current while it is mounted. */
export function mediaQuery(query: string) {
	const state = $state({ matches: false });
	$effect(() => {
		if (typeof window.matchMedia !== 'function') return;
		const mq = window.matchMedia(query);
		state.matches = mq.matches;
		const on = () => (state.matches = mq.matches);
		mq.addEventListener?.('change', on);
		return () => mq.removeEventListener?.('change', on);
	});
	return state;
}
