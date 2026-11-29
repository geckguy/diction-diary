<script lang="ts">
	// The daily flow: optional prep → 3-2-1 → record → review → upload.
	// flow.ts holds the rules; dispatch() runs the side effects of each phase
	// change, and this page owns the recorder's lifecycle. An unsent take is
	// only ever dropped through the inline "Discard this take?" confirm.
	import { beforeNavigate, goto } from '$app/navigation';
	import { page } from '$app/state';
	import { getSession, getSettings, getToday, uploadSession } from '#lib/api.ts';
	import HealthPanel from '#lib/components/HealthPanel.svelte';
	import { couldNot, NETWORK_ERROR, uploadFailure } from '#lib/errors.ts';
	import { createHealth } from '#lib/health.svelte.ts';
	import {
		COUNTDOWN,
		hasTake,
		initial,
		keyEvent,
		next,
		type FlowEvent,
		type FlowState,
		type Limits
	} from '#lib/record/flow.ts';
	import { createRecorder, MIC_ENDED } from '#lib/record/recorder.svelte.ts';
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
		NotReadableError: 'The browser could not read from the microphone.',
		[MIC_ENDED]: 'The microphone stopped.'
	};
	const MIC_STOPPED_TAKE = 'The microphone stopped during the recording.';
	const START_FAILED = 'The recording could not start.';

	const params = page.url.searchParams;
	const withPrep = params.get('prep') === '1';
	const parentParam = params.get('parent');
	const parentId = parentParam !== null && /^\d+$/.test(parentParam) ? Number(parentParam) : null;

	// Recording waits for the health checks (Decision 2), as on Today.
	const health = createHealth();
	const recorder = createRecorder(undefined, { onlost: micLost });
	const motion = reducedMotion();

	let limits = $state<Limits | null>(null);
	let prompt = $state<string | null>(null);
	let topicId = $state<string | null>(null);
	let loadError = $state<string | null>(null);
	let flow = $state<FlowState | null>(null);
	let notes = $state('');
	/** Set when the microphone stopped during a take. */
	let notice = $state<string | null>(null);
	/** True while a take cut short by the microphone is being collected. */
	let losing = false;
	/** Where a navigation held by the discard confirm was going. */
	let leaveTo: URL | null = null;
	let main = $state<HTMLElement | null>(null);

	/** The finished take; kept through a failed upload so it can be sent again. */
	let blob: Blob | null = null;
	let pending: Promise<Blob> | null = null;
	let audioUrl = $state<string | null>(null);
	/** Bumped when a take is thrown away, so a stop or upload that settles late is ignored. */
	let takeNo = 0;
	let gone = false;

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
			throw new Error(couldNot(e, `load ${what}`));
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
		if (losing && e.type !== 'MIC_LOST') return;
		// Nothing starts without a working microphone and passing health checks. A take
		// already under way is never stopped by a health change.
		if (e.type === 'SPEAK' && (recorder.mic !== 'ready' || !health.canRecord)) return;
		if (e.type === 'PREP' && !health.canRecord) return;
		if (e.type === 'SPEAK' || e.type === 'PREP') notice = null;
		const prev = flow.phase;
		const s = next(flow, e, limits);
		if (s === flow) return;
		flow = s;
		const now = s.phase;
		const leaving = e.type === 'DISCARD' ? leaveTo : null;
		if (s.confirm === null) leaveTo = null;

		// Prep that runs out while recording is off goes back to ready.
		if (now === 'countdown' && prev === 'prep' && !health.canRecord) {
			flow = initial(limits, false);
			notes = '';
			return;
		}

		if (now === 'countdown' && prev !== 'countdown') notes = '';

		if (now === 'recording' && prev !== 'recording') {
			// The mic may have gone while prep or the countdown ran.
			if (recorder.mic !== 'ready') {
				flow = initial(limits, false);
				return;
			}
			try {
				recorder.start();
			} catch {
				// Reset the recorder so the next attempt starts clean.
				notice = START_FAILED;
				flow = initial(limits, false);
				recorder.close();
				recorder.open();
				return;
			}
		}

		// STOP, or a TICK that reached max. (MIC_LOST collects its own take.)
		if (prev === 'recording' && (now === 'review' || now === 'short') && e.type !== 'MIC_LOST') {
			const n = takeNo;
			pending = recorder.stop().then((b) => {
				if (n === takeNo && !gone) {
					blob = b;
					audioUrl = URL.createObjectURL(b);
				}
				return b;
			});
		}

		// The take is thrown away: Cancel in the countdown, or Discard in the confirm.
		if ((e.type === 'REDO' || e.type === 'DISCARD') && now === 'ready') {
			notice = null;
			dropTake();
			// Release the mic, then take it again for the next attempt, unless leaving.
			recorder.close();
			if (leaving !== null) leave(leaving);
			else recorder.open();
		}

		if (now === 'uploading' && prev !== 'uploading') upload();
	}

	function leave(url: URL) {
		if (url.origin === location.origin) goto(url.pathname + url.search + url.hash);
		else location.href = url.href;
	}

	// Leaving with an unsent take asks first, in the page, and so does leaving while
	// it uploads: if that upload then fails, nothing is left to send again. A tab
	// close or reload can only get the browser's own prompt (onbeforeunload below).
	// Once the server has the take (phase 'sent'), nothing is held.
	beforeNavigate((nav) => {
		if (nav.type === 'leave' || flow === null || !hasTake(flow.phase)) return;
		// With no target there is nowhere to go after Discard: the tab-close prompt covers it.
		const to = nav.to?.url;
		if (to === undefined) return;
		nav.cancel();
		dispatch({ type: 'LEAVE' });
		if (flow?.confirm === 'leave') leaveTo = to;
	});

	function onbeforeunload(e: BeforeUnloadEvent) {
		if (flow === null || !hasTake(flow.phase)) return;
		e.preventDefault();
		e.returnValue = '';
	}

	/** The input ended by itself. During a take, keep what came through. */
	function micLost() {
		if (flow?.phase !== 'recording') return;
		notice = MIC_STOPPED_TAKE;
		losing = true;
		const n = takeNo;
		pending = recorder.stop().then((b) => {
			losing = false;
			if (n !== takeNo || gone) return b;
			const captured = b.size > 0;
			if (captured) {
				blob = b;
				audioUrl = URL.createObjectURL(b);
			} else {
				dropTake();
			}
			dispatch({ type: 'MIC_LOST', captured });
			return b;
		});
	}

	function retryMic() {
		notice = null;
		recorder.open();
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
			const { text, permanent } = uploadFailure(err);
			dispatch({ type: 'UPLOAD_FAIL', error: text, permanent });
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

	/** Any user action lets a context that autoplay rules suspended start. */
	function onclick() {
		recorder.resume();
	}

	function onkeydown(e: KeyboardEvent) {
		recorder.resume();
		if (flow === null || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return;
		const ev = keyEvent(flow.phase, e.key, e.target, flow.confirm !== null);
		if (ev === null) return;
		e.preventDefault();
		dispatch(ev);
	}

	const phase = $derived(flow?.phase ?? null);
	const confirm = $derived(flow?.confirm ?? null);

	/**
	 * What the live region says: each phase once, as it starts. The count and the
	 * clock are left out, so ticks never re-announce.
	 */
	const announcement = $derived.by(() => {
		switch (phase) {
			case 'countdown':
				return `Recording starts in ${COUNTDOWN} seconds`;
			case 'recording':
				return 'Recording';
			case 'review':
				return `Recording stopped, ${mmss(flow?.elapsed ?? 0)}`;
			case 'short':
				return 'Too short';
			case 'uploading':
			case 'sent':
				return 'Uploading';
			case 'upload_failed':
				return 'Upload failed';
			default:
				return '';
		}
	});

	// Focus follows the flow, so it never falls to <body> when a button unmounts.
	// A phase change focuses that phase's primary control (the first load leaves
	// focus alone, except that prep focuses its notes). The confirm's Keep it takes
	// focus when it opens; cancelled, focus goes back to Redo, or to the link the
	// speaker was leaving by.
	let last: { phase: typeof phase; confirm: typeof confirm } = { phase: null, confirm: null };
	$effect(() => {
		const now = { phase, confirm };
		const was = last;
		last = now;
		if (main === null || now.phase === null) return;
		let target: string | null = null;
		if (now.confirm !== null) {
			// The safe answer takes focus, so a reflexive Space or Enter keeps the take;
			// Discard is one Tab away, and R discards. Also when the confirm changes
			// kind, or the phase changes under it and its buttons are new.
			if (was.confirm !== now.confirm || was.phase !== now.phase) target = '[data-focus="keep"]';
		} else if (was.confirm !== null && was.phase === now.phase) {
			target = was.confirm === 'leave' ? '.back a' : '[data-focus~="redo"]';
		} else if (was.phase !== now.phase && (was.phase !== null || now.phase === 'prep')) {
			target = '[data-focus~="primary"]';
		}
		if (target !== null) {
			wanted = target;
			focusWanted();
		}
	});

	/**
	 * The control focus is waiting for. Start speaking is disabled while the mic
	 * reopens after a discard, so the move is retried once it is enabled, as long
	 * as focus has not gone anywhere else meanwhile.
	 */
	let wanted: string | null = null;
	function focusWanted() {
		if (wanted === null || main === null) return;
		const el = main.querySelector<HTMLElement>(wanted);
		if (el === null || (el as HTMLButtonElement).disabled) return;
		wanted = null;
		if (document.activeElement !== el) el.focus();
	}
	$effect(() => {
		if (!canStart) return;
		if (document.activeElement === null || document.activeElement === document.body) focusWanted();
		else wanted = null;
	});
	const micReady = $derived(recorder.mic === 'ready');
	const canStart = $derived(micReady && health.canRecord);
	/** The health panel shows only before a take starts. */
	const idle = $derived(phase === 'ready' || phase === 'prep');
	const showPanel = $derived(idle && health.report !== null && !health.canRecord);
	/** Silence means something only while the mic is live for a take, never after Stop. */
	const silent = $derived(
		micReady &&
			recorder.silentFor >= SILENT_AFTER &&
			(phase === 'ready' || phase === 'countdown' || phase === 'recording')
	);
	/** The ring reads in decibels: -60 dBFS is empty, 0 dBFS is full. */
	const ringLevel = $derived(
		recorder.level > 0 ? Math.max(0, Math.min(1, 1 + (20 * Math.log10(recorder.level)) / 60)) : 0
	);
</script>

<svelte:window {onkeydown} {onclick} {onbeforeunload} />

{#snippet redo()}
	<Button
		variant="quiet"
		class="redo"
		data-focus="redo"
		aria-keyshortcuts="R"
		onclick={() => dispatch({ type: 'REDO' })}
		><span class="redo-word">Redo</span> <kbd aria-hidden="true">R</kbd></Button
	>
{/snippet}

{#snippet discardConfirm()}
	{#if phase === 'uploading'}
		<!-- Leaving drops nothing yet: the upload carries on, unwatched. -->
		<div class="confirm" role="group" aria-labelledby="discard-q" aria-describedby="discard-why">
			<p id="discard-q" class="confirm-q">Leave before the upload finishes?</p>
			<p id="discard-why" class="hint">If it fails after you leave, this take is lost.</p>
			<div class="actions">
				<Button variant="primary" onclick={() => dispatch({ type: 'DISCARD' })}>Leave</Button>
				<Button variant="quiet" data-focus="keep" onclick={() => dispatch({ type: 'KEEP' })}
					>Stay</Button
				>
			</div>
			<p class="hint"><kbd>R</kbd> to leave, <kbd>Esc</kbd> to stay</p>
		</div>
	{:else}
		<div class="confirm" role="group" aria-labelledby="discard-q">
			<p id="discard-q" class="confirm-q">Discard this take?</p>
			<div class="actions">
				<Button variant="primary" onclick={() => dispatch({ type: 'DISCARD' })}>Discard</Button>
				<Button variant="quiet" data-focus="keep" onclick={() => dispatch({ type: 'KEEP' })}
					>Keep it</Button
				>
			</div>
			<p class="hint"><kbd>R</kbd> to discard, <kbd>Esc</kbd> to keep it</p>
		</div>
	{/if}
{/snippet}

<svelte:head>
	<title>Record · Diction Diary</title>
</svelte:head>

<main class="mx-auto max-w-6xl px-4 pb-24 sm:px-8 lg:px-16" bind:this={main}>
	<!-- The page's own heading, mounted whatever loads or fails, as on Today; the
	     topic sits under it. -->
	<h1 class="sr-only">Record</h1>
	<p class="back"><a href="/">Back to today</a></p>
	<!-- Always mounted, so a change is announced: a region added with its text often is not. -->
	<p id="phase-status" class="sr-only" role="status">{announcement}</p>

	{#if limits === null || flow === null}
		{#if loadError !== null}
			<p class="note mb-4" role="alert">{loadError}</p>
			<Button onclick={load}>Try again</Button>
		{:else}
			<p class="text-ink-2">Loading…</p>
		{/if}
	{:else}
		<div class="stage">
			{#if prompt !== null}<h2 class="topic">{prompt}</h2>{/if}
			{#if parentId !== null}<p class="again">Another take on this topic.</p>{/if}

			{#if idle && health.error !== null}
				<p class="note" role="alert">
					{health.error === NETWORK_ERROR
						? 'Could not reach the server.'
						: 'The server could not check health.'}
				</p>
			{/if}
			{#if showPanel && health.report !== null}
				<section class="gate" aria-labelledby="getting-ready">
					<h2 id="getting-ready" class="gate-title">Getting ready</h2>
					<p class="text-ink-2">Recording needs ffmpeg, the data folder and the speech model.</p>
					<HealthPanel
						report={health.report}
						modelState={health.modelState}
						modelProgress={health.modelProgress}
						onretrymodel={() => health.retryModel()}
					/>
					{#if health.modelRetryError !== null && health.modelState === 'error'}
						<p class="note">{couldNot(health.modelRetryError, 'restart the model load')}</p>
					{/if}
				</section>
			{/if}
			{#if idle && (health.error !== null || showPanel)}
				<Button onclick={() => health.recheck()}>Re-check</Button>
			{/if}

			{#if notice !== null}
				<p class="note" role="alert">{notice}</p>
			{/if}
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
				{#if notice === null}
					<p class="note" role="alert">
						{MIC_ERROR[recorder.error ?? ''] ?? 'Could not open the microphone.'}
					</p>
				{/if}
				{#if idle}<Button onclick={retryMic}>Try the microphone again</Button>{/if}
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
					<textarea bind:value={notes} rows="6" data-focus="primary"></textarea>
				</label>
				<div class="actions">
					<Button variant="primary" onclick={() => dispatch({ type: 'SPEAK' })} disabled={!canStart}
						>Start speaking</Button
					>
				</div>
			{:else if phase === 'countdown'}
				<div class="dial">
					<LevelRing level={ringLevel} live={micReady} />
					<p class="count" class:still={motion.reduced}>
						{#key Math.ceil(flow.count)}<span class="num">{Math.ceil(flow.count)}</span>{/key}
					</p>
				</div>
				<div class="actions">
					<Button variant="quiet" data-focus="primary" onclick={() => dispatch({ type: 'REDO' })}
						>Cancel</Button
					>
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
					{#if confirm !== null}
						{@render discardConfirm()}
					{:else}
						<div class="actions">
							<Button
								variant="primary"
								data-focus="primary"
								onclick={() => dispatch({ type: 'STOP' })}>Stop</Button
							>
							{@render redo()}
						</div>
						<p class="hint"><kbd>Space</kbd> to stop</p>
					{/if}
				{:else}
					<div class="actions">
						<Button
							variant="primary"
							recording
							data-focus="primary"
							onclick={() => dispatch({ type: 'SPEAK' })}
							disabled={!canStart}>Start speaking</Button
						>
						{#if limits.prep_seconds > 0}
							<Button
								variant="quiet"
								onclick={() => dispatch({ type: 'PREP' })}
								disabled={!health.canRecord}>Prep first ({mmss(limits.prep_seconds)})</Button
							>
						{/if}
					</div>
					{#if canStart}<p class="hint"><kbd>Space</kbd> to start speaking</p>{/if}
				{/if}
			{:else}
				<!-- review, short, uploading, upload_failed, sent: the take is done -->
				<p class="took"><span class="num">{mmss(flow.elapsed)}</span> recorded</p>
				{#if audioUrl !== null}
					<audio controls src={audioUrl} aria-label="Your recording"></audio>
				{/if}

				<!-- The notes stay put while the confirm stands in for the actions. -->
				{#if phase === 'short'}
					<p class="note" id="short-why">
						This take is {mmss(flow.elapsed)}, under the {mmss(limits.short_warning_seconds)} the analysis
						needs for useful feedback.
					</p>
				{:else if phase === 'uploading' || phase === 'sent'}
					<!-- Not a live region itself: #phase-status announces the upload. -->
					<p class="uploading text-ink-2" tabindex="-1" data-focus="primary">Uploading…</p>
				{:else if phase === 'upload_failed'}
					<!-- #phase-status says "Upload failed"; the primary action carries this as its description. -->
					<p class="note" id="upload-why">{flow.error}</p>
				{/if}

				{#if confirm !== null}
					{@render discardConfirm()}
				{:else if phase === 'short'}
					<div class="actions">
						<Button
							variant="primary"
							data-focus="primary"
							aria-describedby="short-why"
							onclick={() => dispatch({ type: 'SUBMIT_ANYWAY' })}>Submit anyway</Button
						>
						{@render redo()}
					</div>
				{:else if phase === 'review'}
					<div class="actions">
						<Button
							variant="primary"
							data-focus="primary"
							onclick={() => dispatch({ type: 'SUBMIT' })}>Submit</Button
						>
						{@render redo()}
					</div>
					<p class="hint"><kbd>Enter</kbd> to submit</p>
				{:else if phase === 'upload_failed'}
					<div class="actions">
						{#if flow.permanent}
							<!-- The server refused these bytes; sending them again cannot pass. -->
							<Button
								variant="primary"
								data-focus="primary redo"
								aria-describedby="upload-why"
								onclick={() => dispatch({ type: 'REDO' })}>Redo</Button
							>
						{:else}
							<Button
								variant="primary"
								data-focus="primary"
								aria-describedby="upload-why"
								onclick={() => dispatch({ type: 'SUBMIT' })}>Try again</Button
							>
							<Button variant="quiet" data-focus="redo" onclick={() => dispatch({ type: 'REDO' })}
								>Redo</Button
							>
						{/if}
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
	.gate {
		display: grid;
		gap: var(--space-3);
		width: min(100%, var(--measure));
		text-align: left;
	}
	.gate-title {
		margin: 0;
		font: 400 var(--step-3) / var(--leading-tight) var(--face-display);
	}
	.gate p {
		margin: 0;
	}
	.topic {
		margin: 0 0 var(--space-3);
		max-width: 34rem;
		font: 400 var(--step-1) / 1.4 var(--face-display);
		color: var(--ink);
		text-wrap: balance;
	}
	/* The retry line belongs to the topic: it sits tight under it, and the
	   topic's own space below moves to the line. */
	.topic:has(+ .again) {
		margin-bottom: 0;
	}
	.again {
		margin: calc(-1 * var(--space-2)) 0 var(--space-3);
		font: 400 var(--step--1) / 1.4 var(--face-serif);
		color: var(--ink-2);
	}
	.note {
		margin: 0;
		max-width: var(--measure);
		border-left: 2px solid var(--accent);
		padding-left: var(--space-4);
		text-align: left;
	}
	/* The clocks are display figures: Young Serif keeps tabular, lining figures. */
	.num {
		font-family: var(--face-display);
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
	/* Focused only so focus has somewhere to be while the take uploads. */
	.uploading:focus {
		outline: none;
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
	/* The underline belongs to the word: a quiet button's own underline would run
	   under the kbd chip too, since a flex item inherits it. */
	.actions :global(.btn.redo) {
		text-decoration: none;
	}
	.redo-word {
		text-decoration: underline;
		text-decoration-color: var(--border);
		text-underline-offset: 0.25em;
		transition: text-decoration-color var(--dur-1) var(--ease-out);
	}
	:global(.btn.redo:hover:not(:disabled)) .redo-word {
		text-decoration-color: var(--ink);
	}
	/* The confirm stands in the actions' place, in the same quiet type. */
	.confirm {
		display: grid;
		justify-items: center;
		gap: var(--space-3);
	}
	.confirm-q {
		margin: 0;
		font-weight: 600;
		color: var(--ink);
	}
	.hint {
		margin: 0;
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	kbd {
		font: 400 var(--step--1) / 1 var(--face-serif);
		border: 1px solid var(--line);
		border-bottom-width: 2px;
		border-radius: var(--r-sm);
		padding: 0.15rem 0.35rem;
	}
</style>
