// The health poll loop, shared by every screen that gates on it.
//
// While something is failing (e.g. the model is still downloading), keep polling.
// Polls are shallow when they can be: a deep check can start a real `claude -p`
// login probe. They stay deep while the login check has not passed, because the
// backend answers "checking" until its startup probe finishes, and the user may
// log in after a failure; the backend caches the probe (at most one per 60 s).
import { untrack } from 'svelte';
import { ApiError, getHealth, keepLoginCheck, loadModel, type HealthReport } from '#lib/api.ts';
import { message, NETWORK_ERROR } from '#lib/errors.ts';

// `error` is NETWORK_ERROR when the request never got an answer; re-exported for
// the screens that already import it from here.
export { NETWORK_ERROR };

/** ModelStatus.state on the backend, as the `transcriber_model` check's detail encodes it. */
export const MODEL_STATES = [
	'checking',
	'missing',
	'downloading',
	'loading',
	'ready',
	'error'
] as const;
export type ModelState = (typeof MODEL_STATES)[number];

/** Recording needs these (Decision 2); a failing claude check only warns. */
const RECORD_NEEDS = ['ffmpeg', 'data_dir', 'transcriber_model'];
const COACH_NEEDS = ['claude_installed', 'claude_login'];

const POLL_MS = 3000;

/**
 * The backend's claude_login detail before its startup probe has answered
 * (CLAUDE_CHECKING_DETAIL in health.py). Not a result: the user may well be signed in.
 */
const LOGIN_CHECKING = /^checking\b/;

function loginPending(r: HealthReport | null): boolean {
	return r === null || r.checks.some((c) => c.name === 'claude_login' && !c.ok);
}

/** The state word that starts the detail: "ready", "downloading 42%", "error: …". */
function modelStateOf(r: HealthReport | null): ModelState | null {
	const detail = r?.checks.find((c) => c.name === 'transcriber_model')?.detail;
	const word = detail?.split(/[\s:]/, 1)[0];
	return MODEL_STATES.find((s) => s === word) ?? null;
}

/** The percentage in "downloading 42%", or null when not downloading. */
function modelProgressOf(r: HealthReport | null): number | null {
	if (modelStateOf(r) !== 'downloading') return null;
	const detail = r!.checks.find((c) => c.name === 'transcriber_model')!.detail;
	const pct = /(\d+(?:\.\d+)?)\s*%/.exec(detail);
	return pct ? Math.min(100, Number(pct[1])) : null;
}

/**
 * Starts polling `/api/health` and stops when the calling component is destroyed.
 * Call it during component init (or inside `$effect.root`).
 */
export function createHealth(opts: { pollMs?: number } = {}) {
	const pollMs = opts.pollMs ?? POLL_MS;

	let report = $state<HealthReport | null>(null);
	let error = $state<string | null>(null);
	/** Why the last Try loading again failed; separate from `error`, which is the health check's. */
	let modelRetryError = $state<string | null>(null);

	const canRecord = $derived(
		report !== null &&
			RECORD_NEEDS.every((name) => report!.checks.some((c) => c.name === name && c.ok))
	);
	// Only a finished check warns: "checking" says nothing yet about the sign-in.
	const coachWarning = $derived(
		report !== null &&
			report.checks.some(
				(c) =>
					COACH_NEEDS.includes(c.name) &&
					!c.ok &&
					!(c.name === 'claude_login' && LOGIN_CHECKING.test(c.detail))
			)
	);
	const modelState = $derived(modelStateOf(report));
	const modelProgress = $derived(modelProgressOf(report));

	let seq = 0; // the latest check; older answers are dropped
	let timer: ReturnType<typeof setTimeout> | undefined;
	let stopped = false;

	/** One check, then the next poll while anything fails. */
	async function check(deep: boolean) {
		const mine = ++seq;
		clearTimeout(timer);
		try {
			const next = await getHealth(deep);
			if (mine !== seq) return;
			// A failed retry's message is about the state it failed in; once the model
			// moves on, it no longer applies.
			if (modelStateOf(next) !== modelStateOf(report)) modelRetryError = null;
			report = keepLoginCheck(report, next);
			error = null;
		} catch (e) {
			if (mine !== seq) return;
			error = message(e);
		}
		if (!stopped && (error !== null || !report?.ok)) {
			timer = setTimeout(() => check(loginPending(report)), pollMs);
		}
	}

	function stop() {
		stopped = true;
		clearTimeout(timer);
	}

	/** Restarts a failed model load, then re-checks. 409 (no load needed) and 404
	 * (no such route, under --dev-fakes) just re-check. */
	async function retryModel() {
		try {
			await loadModel();
		} catch (e) {
			const harmless = e instanceof ApiError && (e.status === 409 || e.status === 404);
			if (!harmless) {
				modelRetryError = message(e);
				return; // the poll loop is still running while the model is failing
			}
		}
		modelRetryError = null;
		await check(loginPending(report));
	}

	// The loop reads `report`, which must not re-run this effect.
	$effect(() => {
		untrack(() => {
			stopped = false;
			check(true);
		});
		return stop;
	});

	return {
		get report() {
			return report;
		},
		get error() {
			return error;
		},
		get canRecord() {
			return canRecord;
		},
		get coachWarning() {
			return coachWarning;
		},
		get modelState() {
			return modelState;
		},
		/** 0–100 while the model downloads, else null. */
		get modelProgress() {
			return modelProgress;
		},
		get modelRetryError() {
			return modelRetryError;
		},
		/** A deep check now; resumes polling if it finds a failure. */
		recheck: () => check(true),
		retryModel,
		stop
	};
}
