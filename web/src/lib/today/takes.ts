import type { Session } from '#lib/api.ts';

export type TakeGroup = { head: Session; retries: Session[] };

/** Today's sessions as chains: each first take, then its retries in order.
 * A retry whose earlier take is not in the list (from another day) heads its own group. */
export function groupTakes(sessions: Session[]): TakeGroup[] {
	const byId = new Map(sessions.map((s) => [s.id, s]));
	const groups = new Map<number, TakeGroup>();
	for (const s of sessions) {
		let root = s;
		const seen = new Set<number>();
		while (root.parent_session_id !== null && byId.has(root.parent_session_id)) {
			if (seen.has(root.id)) break; // a cycle should never happen; don't hang on one
			seen.add(root.id);
			root = byId.get(root.parent_session_id)!;
		}
		const group = groups.get(root.id);
		if (group === undefined) groups.set(root.id, { head: s, retries: [] });
		else group.retries.push(s);
	}
	return [...groups.values()];
}
