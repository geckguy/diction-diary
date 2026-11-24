/**
 * A generation counter for requests that replace the same state, like the Feedback
 * page's poll: `next()` starts a request and returns a check that stays true only
 * while no newer request has started (and `stop()` has not been called).
 */
export function generations() {
	let gen = 0;
	return {
		next() {
			const mine = ++gen;
			return () => mine === gen;
		},
		stop() {
			gen++;
		}
	};
}
