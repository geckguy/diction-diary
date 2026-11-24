// The record screen's state machine: prep → countdown → recording → review or
// short → uploading (→ upload_failed). Pure; the page runs the side effects.
// Throwing a take away always takes two steps: REDO or LEAVE opens a confirm,
// and only DISCARD drops the audio.
import type { Settings } from '#lib/api.ts';
import { ownsKey } from '#lib/keys.ts';

export type Limits = Pick<
	Settings,
	| 'prep_seconds'
	| 'min_record_seconds'
	| 'target_record_seconds'
	| 'max_record_seconds'
	| 'short_warning_seconds'
>;

export type Phase =
	'ready' | 'prep' | 'countdown' | 'recording' | 'review' | 'short' | 'uploading' | 'upload_failed';

export type FlowState = {
	phase: Phase;
	/** Seconds of prep left. */
	prepLeft: number;
	/** Seconds of countdown left; shown rounded up (3, 2, 1). */
	count: number;
	/** Seconds recorded. */
	elapsed: number;
	/** Why the last upload failed. */
	error: string | null;
	/**
	 * Open while "Discard this take?" waits for an answer: 'redo' from Redo or R,
	 * 'leave' from navigating away. The take carries on underneath, recording included.
	 */
	confirm: 'redo' | 'leave' | null;
};

export type FlowEvent =
	| { type: 'PREP' }
	| { type: 'SPEAK' }
	| { type: 'TICK'; dt: number }
	| { type: 'STOP' }
	/** Redo: asks first when there is audio to lose; the countdown cancels at once. */
	| { type: 'REDO' }
	/** Navigating away with an unsent take: asks first. */
	| { type: 'LEAVE' }
	/** The confirm's answers. */
	| { type: 'DISCARD' }
	| { type: 'KEEP' }
	| { type: 'SUBMIT' }
	| { type: 'SUBMIT_ANYWAY' }
	| { type: 'UPLOAD_OK' }
	| { type: 'UPLOAD_FAIL'; error: string }
	/** The input ended during a take; `captured` says whether any audio came through. */
	| { type: 'MIC_LOST'; captured: boolean };

/** Seconds of 3-2-1 before a take. */
export const COUNTDOWN = 3;

export function initial(limits: Limits, withPrep: boolean): FlowState {
	return {
		phase: withPrep && limits.prep_seconds > 0 ? 'prep' : 'ready',
		prepLeft: limits.prep_seconds,
		count: COUNTDOWN,
		elapsed: 0,
		error: null,
		confirm: null
	};
}

/** True in the phases that hold audio the speaker has not sent. */
export function hasTake(phase: Phase): boolean {
	return (
		phase === 'recording' || phase === 'review' || phase === 'short' || phase === 'upload_failed'
	);
}

const countdown = (s: FlowState): FlowState => ({ ...s, phase: 'countdown', count: COUNTDOWN });

/** Where a take ends: too short for a full review, or ready to review. */
const stopped = (s: FlowState, limits: Limits): FlowState => ({
	...s,
	phase: s.elapsed < limits.short_warning_seconds ? 'short' : 'review'
});

export function next(s: FlowState, e: FlowEvent, limits: Limits): FlowState {
	switch (e.type) {
		case 'PREP':
			return s.phase === 'ready' && limits.prep_seconds > 0
				? { ...s, phase: 'prep', prepLeft: limits.prep_seconds }
				: s;
		case 'SPEAK':
			return s.phase === 'ready' || s.phase === 'prep' ? countdown(s) : s;
		case 'TICK': {
			if (!(e.dt > 0)) return s;
			if (s.phase === 'prep') {
				const prepLeft = s.prepLeft - e.dt;
				return prepLeft <= 0 ? countdown({ ...s, prepLeft: 0 }) : { ...s, prepLeft };
			}
			if (s.phase === 'countdown') {
				const count = s.count - e.dt;
				return count <= 0 ? { ...s, phase: 'recording', count: 0, elapsed: 0 } : { ...s, count };
			}
			if (s.phase === 'recording') {
				const elapsed = s.elapsed + e.dt;
				return elapsed >= limits.max_record_seconds
					? stopped({ ...s, elapsed: limits.max_record_seconds }, limits)
					: { ...s, elapsed };
			}
			return s;
		}
		case 'STOP':
			return s.phase === 'recording' && s.confirm === null ? stopped(s, limits) : s;
		case 'REDO':
			if (s.phase === 'countdown') return initial(limits, false);
			return hasTake(s.phase) && s.confirm === null ? { ...s, confirm: 'redo' } : s;
		case 'LEAVE':
			return hasTake(s.phase) && s.confirm !== 'leave' ? { ...s, confirm: 'leave' } : s;
		case 'DISCARD':
			return s.confirm !== null ? initial(limits, false) : s;
		case 'KEEP':
			return s.confirm !== null ? { ...s, confirm: null } : s;
		case 'SUBMIT':
			return (s.phase === 'review' || s.phase === 'upload_failed') && s.confirm === null
				? { ...s, phase: 'uploading', error: null }
				: s;
		case 'SUBMIT_ANYWAY':
			return s.phase === 'short' && s.confirm === null
				? { ...s, phase: 'uploading', error: null }
				: s;
		case 'UPLOAD_OK':
			return s; // the page moves on to the session
		case 'MIC_LOST':
			if (s.phase !== 'recording') return s;
			return e.captured ? stopped(s, limits) : initial(limits, false);
		case 'UPLOAD_FAIL':
			return s.phase === 'uploading' ? { ...s, phase: 'upload_failed', error: e.error } : s;
	}
}

/**
 * The shortcut for `key` in `phase`: Space starts (ready) and stops (recording),
 * R asks to redo (recording, review, short), Enter submits (review). While the
 * discard confirm is open, R discards and Esc keeps the take; nothing else
 * fires. Null when focus is somewhere that uses the key itself, such as the
 * prep scratchpad. The caller drops presses with Ctrl, Meta or Alt held, and repeats.
 */
export function keyEvent(
	phase: Phase,
	key: string,
	target: EventTarget | null,
	confirming = false
): FlowEvent | null {
	if (ownsKey(target, key)) return null;
	if (confirming) {
		if (key === 'r' || key === 'R') return { type: 'DISCARD' };
		if (key === 'Escape') return { type: 'KEEP' };
		return null;
	}
	if (key === ' ') {
		if (phase === 'ready') return { type: 'SPEAK' };
		if (phase === 'recording') return { type: 'STOP' };
		return null;
	}
	if (key === 'r' || key === 'R') {
		return phase === 'recording' || phase === 'review' || phase === 'short'
			? { type: 'REDO' }
			: null;
	}
	if (key === 'Enter' && phase === 'review') return { type: 'SUBMIT' };
	return null;
}
