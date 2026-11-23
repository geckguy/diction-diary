<script lang="ts">
	// The daily flow: optional prep → 3-2-1 → record → review → upload.
	// flow.ts holds the rules; dispatch() runs the side effects of each phase
	// change, and this page owns the recorder's lifecycle.
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { ApiError, getSession, getSettings, getToday, uploadSession } from '#lib/api.ts';
	import { NETWORK_ERROR } from '#lib/health.svelte.ts';
	import {
		initial,
		keyEvent,
		next,
		type FlowEvent,
		type FlowState,
		type Limits
	} from '#lib/record/flow.ts';
	import { createRecorder } from '#lib/record/recorder.svelte.ts';
	import Button from '#lib/ui/Button.svelte';
	import LevelRing from '#lib/ui/LevelRing.svelte';
	import TimerArc from '#lib/ui/TimerArc.svelte';
	import { mmss } from '#lib/ui/kinds.ts';
	import { reducedMotion } from '#lib/ui/motion.svelte.ts';

	const TICK_MS = 100;
	const SILENT_AFTER = 3;
	/** What the browser reported when the microphone would not open. */
	const MIC_ERROR: Record<string, string> = {
		NotFoundError: 'No microphone was found.',
		NotReadableError: 'The browser could not read from the microphone.'
	};

	const params = page.url.searchParams;
	const withPrep = params.get('prep') === '1';
	const parentParam = params.get('parent');
	const parentId = parentParam !== null && /^\d+$/.test(parentParam) ? Number(parentParam) : null;

	const recorder = createRecorder();
	const motion = reducedMotion();

	let limits = $state<Limits | null>(null);
	let prompt = $state<string | null>(null);
	let topicId = $state<string | null>(null);
	let loadError = $state<string | null>(null);
	let flow = $state<FlowState | null>(null);
	let notes = $state('');

	/** The finished take; kept through a failed upload so it can be sent again. */
	let blob: Blob | null = null;
	let pending: Promise<Blob> | null = null;
	let audioUrl = $state<string | null>(null);
	/** Bumped when a take is thrown away, so a stop or upload that settles late is ignored. */
	let takeNo = 0;
	let gone = false;

	function message(e: unknown): string {
		if (e instanceof ApiError) return e.code;
		if (e instanceof TypeError) return NETWORK_ERROR;
		return e instanceof Error ? e.message : String(e);
	}

	async function load() {
		loadError = null;
		try {
			const [s, topic] = await Promise.all([
				getSettings().catch(failed('the recording settings')),
				parentId !== null
					? getSession(parentId).then(
							(d) => ({ id: null, prompt: d.topic?.prompt ?? null }),
							failed('the session to try again')
						)
					: getToday().then(
							(t) => ({ id: t.topic.id, prompt: t.topic.prompt }),
							failed('today’s topic')
						)
			]);
			if (gone) return;
			const {
				prep_seconds,
				min_record_seconds,
				target_record_seconds,
				max_record_seconds,
				short_warning_seconds
			} = s.settings;
			limits = {
				prep_seconds,
				min_record_seconds,
				target_record_seconds,
				max_record_seconds,
				short_warning_seconds
			};
			topicId = topic.id;
			prompt = topic.prompt;
			flow = initial(limits, withPrep);
		} catch (e) {
			loadError = e instanceof Error ? e.message : String(e);
		}
	}

	/** Turns a failed load into the sentence to show. */
	function failed(what: string) {
		return (e: unknown): never => {
			const m = message(e);
			throw new Error(
				m === NETWORK_ERROR ? 'Could not reach the server.' : `Could not load ${what}: ${m}`
			);
		};
	}

	function dropTake() {
		takeNo++;
		blob = null;
		pending = null;
		if (audioUrl !== null) URL.revokeObjectURL(audioUrl);
		audioUrl = null;
	}

	function dispatch(e: FlowEvent) {
		if (flow === null || limits === null) return;
		// Nothing starts without a working microphone.
		if (e.type === 'SPEAK' && recorder.mic !== 'ready') return;
		const prev = flow.phase;
		const s = next(flow, e, limits);
		if (s === flow) return;
		flow = s;
		const now = s.phase;

		if (now === 'countdown' && prev !== 'countdown') notes = '';

		if (now === 'recording' && prev !== 'recording') {
			// The mic may have gone while prep or the countdown ran.
			if (recorder.mic !== 'ready') {
				flow = initial(limits, false);
				return;
			}
			recorder.start();
		}

		// STOP, or a TICK that reached max.
		if (prev === 'recording' && (now === 'review' || now === 'short')) {
			const n = takeNo;
			pending = recorder.stop().then((b) => {
				if (n === takeNo && !gone) {
					blob = b;
					audioUrl = URL.createObjectURL(b);
				}
				return b;
			});
		}

		if (e.type === 'REDO') {
			dropTake();
			// Release the mic, then take it again for the next attempt.
			recorder.close();
			recorder.open();
		}

		if (now === 'uploading' && prev !== 'uploading') upload();
	}

	async function upload() {
		const n = takeNo;
		try {
			const b = blob ?? (await pending);
			if (!b) throw new Error('No recording to send');
			const { id } = await uploadSession(
				b,
				parentId !== null ? { parentId } : { topicId: topicId ?? undefined }
			);
			if (n !== takeNo || gone) return;
			dispatch({ type: 'UPLOAD_OK' });
			recorder.close();
			dropTake();
			goto(`/sessions/${id}`);
		} catch (err) {
			if (n !== takeNo || gone) return;
			dispatch({ type: 'UPLOAD_FAIL', error: message(err) });
		}
	}

	$effect(() => {
		load();
		recorder.open();
		return () => {
			gone = true;
			recorder.close();
			dropTake();
		};
	});

	const ticking = $derived(
		flow !== null &&
			(flow.phase === 'prep' || flow.phase === 'countdown' || flow.phase === 'recording')
	);

	$effect(() => {
		if (!ticking) return;
		let last = performance.now();
		const id = setInterval(() => {
			const t = performance.now();
			dispatch({ type: 'TICK', dt: (t - last) / 1000 });
			last = t;
		}, TICK_MS);
		return () => clearInterval(id);
	});

	function onkeydown(e: KeyboardEvent) {
		if (flow === null || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return;
		const ev = keyEvent(flow.phase, e.key, e.target);
		if (ev === null) return;
		e.preventDefault();
		dispatch(ev);
	}

	const phase = $derived(flow?.phase ?? null);
	const micReady = $derived(recorder.mic === 'ready');
	const silent = $derived(micReady && recorder.silentFor >= SILENT_AFTER);
	/** The ring reads in decibels: -60 dBFS is empty, 0 dBFS is full. */
	const ringLevel = $derived(
		recorder.level > 0 ? Math.max(0, Math.min(1, 1 + (20 * Math.log10(recorder.level)) / 60)) : 0
	);
</script>

<svelte:window {onkeydown} />

<svelte:head>
	<title>Record · Diction Diary</title>
</svelte:head>

<main class="mx-auto max-w-6xl px-4 pb-24 sm:px-8 lg:px-16">
	<p class="back"><a href="/">Back to today</a></p>

	{#if limits === null || flow === null}
		{#if loadError !== null}
			<p class="note mb-4" role="alert">{loadError}</p>
			<Button onclick={load}>Try again</Button>
		{:else}
			<p class="text-ink-2">Loading…</p>
		{/if}
	{:else}
		<div class="stage">
			{#if parentId !== null}<p class="kicker">Try again</p>{/if}
			{#if prompt !== null}<h1 class="topic">{prompt}</h1>{/if}

			{#if recorder.mic === 'blocked'}
				<p class="note" role="alert">
					Microphone access is blocked for this page. Allow it in the browser’s site settings, then
					reload.
				</p>
			{:else if recorder.mic === 'unsupported'}
				<p class="note" role="alert">This browser can’t record audio here.</p>
			{:else if recorder.mic === 'requesting'}
				<p class="text-ink-2" role="status">Waiting for the microphone…</p>
			{:else if recorder.mic === 'error'}
				<p class="note" role="alert">
					{MIC_ERROR[recorder.error ?? ''] ?? 'Could not open the microphone.'}
				</p>
			{:else if silent}
				<p class="note" role="status">No sound from the microphone for 3 seconds</p>
			{/if}

			{#if phase === 'prep'}
				<p class="prep-clock">
					<span class="num">{mmss(Math.ceil(flow.prepLeft))}</span>
					<span class="of">to prepare</span>
				</p>
				<label class="pad">
					<span class="pad-label">Notes (not saved, cleared when you start)</span>
					<textarea bind:value={notes} rows="6"></textarea>
				</label>
				<div class="actions">
					<Button variant="primary" onclick={() => dispatch({ type: 'SPEAK' })} disabled={!micReady}
						>Start speaking</Button
					>
				</div>
			{:else if phase === 'countdown'}
				<div class="dial">
					<LevelRing level={ringLevel} live={micReady} />
					<p class="count" class:still={motion.reduced} aria-live="assertive">
						{#key Math.ceil(flow.count)}<span class="num">{Math.ceil(flow.count)}</span>{/key}
					</p>
				</div>
				<div class="actions">
					<Button variant="quiet" onclick={() => dispatch({ type: 'REDO' })}>Cancel</Button>
				</div>
			{:else if phase === 'ready' || phase === 'recording'}
				<TimerArc
					elapsed={flow.elapsed}
					target={limits.target_record_seconds}
					max={limits.max_record_seconds}
					marks={[limits.min_record_seconds, limits.target_record_seconds]}
					label="aim for {mmss(limits.target_record_seconds)}"
				>
					<LevelRing level={ringLevel} live={micReady} />
				</TimerArc>
				{#if phase === 'recording'}
					<p class="live" class:still={motion.reduced}>
						<span class="rec" aria-hidden="true"></span>Recording
					</p>
					<div class="actions">
						<Button variant="primary" onclick={() => dispatch({ type: 'STOP' })}>Stop</Button>
						<Button variant="quiet" onclick={() => dispatch({ type: 'REDO' })}
							>Redo <kbd>R</kbd></Button
						>
					</div>
					<p class="hint"><kbd>Space</kbd> to stop</p>
				{:else}
					<div class="actions">
						<Button
							variant="primary"
							recording
							onclick={() => dispatch({ type: 'SPEAK' })}
							disabled={!micReady}>Start recording</Button
						>
						{#if limits.prep_seconds > 0}
							<Button variant="quiet" onclick={() => dispatch({ type: 'PREP' })}
								>Prep first ({mmss(limits.prep_seconds)})</Button
							>
						{/if}
					</div>
					{#if micReady}<p class="hint"><kbd>Space</kbd> to start</p>{/if}
				{/if}
			{:else}
				<!-- review, short, uploading, upload_failed: the take is done -->
				<p class="took"><span class="num">{mmss(flow.elapsed)}</span> recorded</p>
				{#if audioUrl !== null}
					<audio controls src={audioUrl} aria-label="Your recording"></audio>
				{/if}

				{#if phase === 'short'}
					<p class="note">
						This take is {mmss(flow.elapsed)}, under {mmss(limits.short_warning_seconds)}.
					</p>
					<div class="actions">
						<Button variant="primary" onclick={() => dispatch({ type: 'SUBMIT_ANYWAY' })}
							>Submit anyway</Button
						>
						<Button variant="quiet" onclick={() => dispatch({ type: 'REDO' })}
							>Redo <kbd>R</kbd></Button
						>
					</div>
				{:else if phase === 'review'}
					<div class="actions">
						<Button variant="primary" onclick={() => dispatch({ type: 'SUBMIT' })}>Submit</Button>
						<Button variant="quiet" onclick={() => dispatch({ type: 'REDO' })}
							>Redo <kbd>R</kbd></Button
						>
					</div>
					<p class="hint"><kbd>Enter</kbd> to submit</p>
				{:else if phase === 'uploading'}
					<p class="text-ink-2" role="status">Uploading…</p>
				{:else if phase === 'upload_failed'}
					<p class="note" role="alert">
						Could not upload the recording: {flow.error === NETWORK_ERROR
							? 'the server could not be reached'
							: flow.error}. The take is kept.
					</p>
					<div class="actions">
						<Button variant="primary" onclick={() => dispatch({ type: 'SUBMIT' })}>Try again</Button
						>
						<Button variant="quiet" onclick={() => dispatch({ type: 'REDO' })}>Redo</Button>
					</div>
				{/if}
			{/if}
		</div>
	{/if}
</main>

<style>
	.back {
		margin: var(--space-5) 0 0;
		font-size: var(--step--1);
	}
	.back a {
		color: var(--ink-2);
	}
	/* Everything but the dial falls away. */
	.stage {
		display: grid;
		justify-items: center;
		text-align: center;
		gap: var(--space-4);
		padding: var(--space-6) 0 var(--space-7);
	}
	.kicker {
		margin: 0;
		font: italic 400 var(--step--1) / 1.4 var(--face-serif);
		color: var(--ink-2);
	}
	.topic {
		margin: 0 0 var(--space-3);
		max-width: 34rem;
		font: italic 400 var(--step-1) / 1.4 var(--face-serif);
		color: var(--ink-2);
		text-wrap: balance;
	}
	.note {
		margin: 0;
		max-width: var(--measure);
		border-left: 2px solid var(--accent);
		padding-left: var(--space-4);
		text-align: left;
	}
	.num {
		font-family: var(--face-mono);
		font-variant-numeric: tabular-nums lining-nums;
	}
	.of {
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	.prep-clock {
		display: grid;
		gap: var(--space-1);
		margin: 0;
	}
	.prep-clock .num {
		font-size: var(--step-4);
		line-height: 1;
	}
	.pad {
		display: grid;
		gap: var(--space-2);
		width: min(100%, 34rem);
		text-align: left;
	}
	.pad-label {
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	.pad textarea {
		font: 400 var(--step-0) / var(--leading-read) var(--face-serif);
		color: var(--ink);
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--r-md);
		padding: var(--space-3);
		resize: vertical;
	}
	.dial {
		position: relative;
		display: grid;
		place-items: center;
		width: min(100%, 22rem);
		aspect-ratio: 1;
	}
	.count {
		position: absolute;
		inset: 0;
		display: grid;
		place-content: center;
		margin: 0;
	}
	.count .num {
		font-size: var(--step-5);
		line-height: 1;
	}
	/* The countdown and the pulse go still under reduced motion (the tokens drop to 0ms too). */
	@media (prefers-reduced-motion: no-preference) {
		.count:not(.still) .num {
			animation: count-in var(--dur-2) var(--ease-out);
		}
		.live:not(.still) .rec {
			animation: pulse var(--dur-pulse) ease-in-out infinite;
		}
	}
	@keyframes count-in {
		from {
			opacity: 0;
			transform: scale(1.15);
		}
	}
	@keyframes pulse {
		50% {
			opacity: 0.35;
		}
	}
	.live {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		margin: 0;
		color: var(--accent);
		font-weight: 600;
	}
	.rec {
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: currentColor;
	}
	.took {
		margin: 0;
		color: var(--ink-2);
	}
	.took .num {
		font-size: var(--step-3);
		color: var(--ink);
	}
	audio {
		width: min(100%, 28rem);
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		align-items: center;
		gap: var(--space-3) var(--space-5);
	}
	.hint {
		margin: 0;
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	kbd {
		font: 500 var(--step--2) / 1 var(--face-mono);
		border: 1px solid var(--line);
		border-bottom-width: 2px;
		border-radius: var(--r-sm);
		padding: 0.15rem 0.35rem;
	}
</style>
