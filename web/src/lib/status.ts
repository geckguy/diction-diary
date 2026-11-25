import type { SessionStatus } from '#lib/api.ts';

/** How each session status reads as a Tag, on Today and in History. */
export const STATUS: Record<SessionStatus, { label: string; tone: 'neutral' | 'ok' | 'fail' }> = {
	recorded: { label: 'Recorded', tone: 'neutral' },
	transcribing: { label: 'Transcribing', tone: 'neutral' },
	analysing: { label: 'Analysing', tone: 'neutral' },
	done: { label: 'Done', tone: 'ok' },
	coach_pending: { label: 'Review pending', tone: 'neutral' },
	failed: { label: 'Failed', tone: 'fail' }
};
