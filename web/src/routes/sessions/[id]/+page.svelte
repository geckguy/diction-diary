<script lang="ts">
	// Processing and Feedback (spec §5 steps 4–6, §9). Polls while the pipeline
	// runs, then shows the coach's review beside the annotated transcript.
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import {
		ApiError,
		getSession,
		getSessionAudio,
		retrySession,
		type ReviewResponse,
		type SessionDetail,
		type SessionStatus,
		type Word
	} from '#lib/api.ts';
	import { NETWORK_ERROR } from '#lib/health.svelte.ts';
	import { displayToken, segments, type Mark, type Segment } from '#lib/feedback/marks.ts';
	import Button from '#lib/ui/Button.svelte';
	import Highlight from '#lib/ui/Highlight.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import Legend from '#lib/ui/Legend.svelte';
	import MarginNote from '#lib/ui/MarginNote.svelte';
	import { KINDS, kindInfo, mmss } from '#lib/ui/kinds.ts';
	import { reducedMotion } from '#lib/ui/motion.svelte.ts';

	const POLL_MS = 1000;
	const PENDING: SessionStatus[] = ['recorded', 'transcribing', 'analysing'];

	const motion = reducedMotion();

	const idParam = $derived(page.params.id ?? '');

	let session = $state<SessionDetail | null>(null);
	let notFound = $state(false);
	/** The last poll failed; the page keeps what it had and tries again. */
	let pollError = $state<string | null>(null);
	let audioState = $state<'idle' | 'loading' | 'ready' | 'missing' | 'error'>('idle');
	let audioUrl = $state<string | null>(null);
	let audioEl = $state<HTMLAudioElement | null>(null);
	let transcriptEl = $state<HTMLElement | null>(null);
	let showRejected = $state(false);
	let retrying = $state(false);
	let retryError = $state<string | null>(null);
	/** The mark whose note Escape dismissed, until it loses focus or the pointer. */
	let dismissed = $state<number | null>(null);

	// Loop state, not reactive. `gen` changes when the session changes or the page
	// unmounts, so answers for an older one are dropped.
	let gen = 0;
	let timer: ReturnType<typeof setTimeout> | undefined;
	let objectUrl: string | null = null;

	function message(e: unknown): string {
		if (e instanceof ApiError) return e.code;
		if (e instanceof TypeError) return NETWORK_ERROR;
		return e instanceof Error ? e.message : String(e);
	}

	function schedule(g: number, id: string) {
		clearTimeout(timer);
		timer = setTimeout(() => poll(g, id), POLL_MS);
	}

	/** Fetches the session; polls again every second while the pipeline runs. */
	async function poll(g: number, id: string) {
		try {
			const s = await getSession(Number(id));
			if (g !== gen) return;
			session = s;
			pollError = null;
			if (PENDING.includes(s.status)) {
				schedule(g, id);
			} else if (s.transcript !== null && (s.status === 'done' || s.status === 'coach_pending')) {
				loadAudio(g, s.id);
			}
		} catch (e) {
			if (g !== gen) return;
			if (e instanceof ApiError && e.status === 404) {
				notFound = true;
				return;
			}
			pollError = message(e);
			schedule(g, id);
		}
	}

	/** Fetched once per session, as a Blob URL: the backend has no Range support, and a
	 * plain src snaps back to 0 on seek (Decision 7). */
	async function loadAudio(g: number, id: number) {
		if (audioState !== 'idle') return;
		audioState = 'loading';
		try {
			const blob = await getSessionAudio(id);
			if (g !== gen) return;
			objectUrl = URL.createObjectURL(blob);
			audioUrl = objectUrl;
			audioState = 'ready';
		} catch (e) {
			if (g !== gen) return;
			audioState = e instanceof ApiError && e.status === 404 ? 'missing' : 'error';
		}
	}

	function stop() {
		gen++;
		clearTimeout(timer);
		if (objectUrl !== null) URL.revokeObjectURL(objectUrl);
		objectUrl = null;
	}

	$effect(() => {
		const id = idParam;
		untrack(() => {
			stop();
			session = null;
			notFound = false;
			pollError = null;
			audioState = 'idle';
			audioUrl = null;
			showRejected = false;
			retryError = null;
			poll(gen, id);
		});
		return stop;
	});

	/** Re-run review (coach_pending) or Retry (failed): restart, then poll again. */
	async function retry() {
		if (session === null) return;
		const g = gen;
		const id = idParam;
		retrying = true;
		retryError = null;
		try {
			const r = await retrySession(session.id);
			if (g !== gen) return;
			session = { ...session, status: r.status };
			poll(g, id);
		} catch (e) {
			if (g !== gen) return;
			retryError =
				e instanceof ApiError && e.code === 'cannot_retry'
					? 'This session can’t be retried right now.'
					: `Could not start it again: ${message(e)}`;
		} finally {
			retrying = false;
		}
	}

	// The transcript

	const words = $derived(session?.transcript?.words ?? []);
	const byIndex = $derived(new Map(words.map((w) => [w.index, w])));
	const segs = $derived(session ? segments(words, session.findings, { showRejected }) : []);
	const hasRejected = $derived(session?.findings.some((f) => f.verdict === 'rejected') ?? false);
	const shownKinds = $derived(KINDS.filter((k) => segs.some((s) => s.display?.kind === k)));
	const coachNotes = $derived(
		session?.findings.filter(
			(f) => (f.verdict === 'rejected' || f.verdict === 'added') && f.note
		) ?? []
	);
	const playable = $derived(audioState === 'ready');

	function seek(t: number) {
		if (!audioEl) return;
		audioEl.currentTime = t;
		audioEl.play()?.catch(() => {});
	}

	/** One handler for every word: a click plays from that word. Keyboard users get a
	 * tab stop per mark (Enter plays from its first word) and the audio controls,
	 * rather than one tab stop per word. */
	function onTranscriptClick(e: MouseEvent) {
		if (!playable || !(e.target instanceof Element)) return;
		const el = e.target.closest<HTMLElement>('[data-idx]');
		const w = el ? byIndex.get(Number(el.dataset.idx)) : undefined;
		if (w) seek(w.start);
	}

	type Issue = ReviewResponse['issues'][number];

	function canHear(issue: Issue): boolean {
		return (
			playable &&
			issue.start_idx !== null &&
			issue.end_idx !== null &&
			byIndex.has(issue.start_idx) &&
			byIndex.has(issue.end_idx)
		);
	}

	/** Plays from the issue's own first word and brings its span into view. */
	function hear(issue: Issue) {
		const w = byIndex.get(issue.start_idx!);
		if (!w) return;
		seek(w.start);
		transcriptEl
			?.querySelector(`[data-idx="${w.index}"]`)
			?.scrollIntoView?.({ block: 'center', behavior: motion.reduced ? 'auto' : 'smooth' });
	}

	const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

	const VERDICT: Record<Mark['state'], string> = {
		confirmed: 'coach confirmed',
		added: 'added by the coach',
		rejected: 'coach dismissed it',
		unreviewed: 'not reviewed'
	};

	/** One line of a mark's note: who flagged it, what the coach said, and why. */
	function markLine(m: Mark): string {
		const head = `${capital(kindInfo[m.kind].label)} “${m.term}”`;
		let body: string;
		if (m.source === 'llm') {
			body = 'added by the coach.';
		} else {
			const f = session?.findings.find((x) => x.id === m.findingId);
			const flag =
				f?.confidence === 'high'
					? 'flagged by Python, high confidence'
					: f?.confidence === 'candidate'
						? 'flagged by Python as a candidate'
						: 'flagged by Python';
			body = `${flag}; ${VERDICT[m.state]}.`;
		}
		return `${head}: ${body}${m.note ? ` ${m.note}` : ''}`;
	}

	// The rest of the page

	const COACH_REASON: Record<string, string> = {
		coach_timeout: 'it took too long',
		coach_exit: 'Claude exited with an error'
	};

	const RUBRIC: [keyof ReviewResponse['rubric'], string][] = [
		['clarity', 'Clarity'],
		['structure', 'Structure'],
		['concision', 'Concision'],
		['vocabulary', 'Vocabulary'],
		['confidence', 'Confidence'],
		['fluency', 'Fluency']
	];

	const numbers = $derived.by(() => {
		if (!session) return null;
		const py = session.metrics.python;
		const confirmed = session.metrics.llm.llm_fillers_confirmed_per_min;
		return {
			duration: session.duration_s ?? py.duration_s ?? null,
			wpm: py.wpm ?? null,
			fillers: confirmed ?? py.fillers_certain_per_min ?? null,
			fillersLabel: confirmed !== undefined ? 'Fillers per min' : 'Certain fillers per min',
			pause: py.longest_pause_s ?? null
		};
	});

	const STAGES = ['Transcribing', 'Analysing', 'Reviewing'];

	/** `analysing` covers both of the last two stages. */
	function stageState(i: number, status: SessionStatus): 'done' | 'current' | 'next' {
		if (status === 'analysing') return i === 0 ? 'done' : 'current';
		return i === 0 ? 'current' : 'next';
	}

	const STATUS_LINE: Partial<Record<SessionStatus, string>> = {
		recorded: 'Waiting to transcribe',
		transcribing: 'Transcribing',
		analysing: 'Analysing and reviewing'
	};

	/** "Tuesday 24 November", read as a local date (a bare ISO date parses as UTC). */
	function longDate(iso: string): string {
		const [y, m, d] = iso.split('-').map(Number);
		return new Date(y, m - 1, d).toLocaleDateString('en-GB', {
			weekday: 'long',
			day: 'numeric',
			month: 'long'
		});
	}

	const fixed1 = (n: number) => n.toFixed(1);
</script>

<svelte:head>
	<title>{session?.topic?.prompt ?? 'Session'} · Diction Diary</title>
</svelte:head>

{#snippet word(w: Word)}
	{@const tok = displayToken(w.text)}
	{#if tok.nonspeech}<span class="nonspeech" data-idx={w.index}>({tok.text})</span>{:else}<span
			data-idx={w.index}>{tok.text}</span
		>{/if}
{/snippet}

{#snippet segment(sg: Segment)}
	{#if sg.pauseBefore !== null}<span class="pause" aria-hidden="true"
			>·{fixed1(sg.pauseBefore)}s</span
		><span class="sr-only">(pause, {fixed1(sg.pauseBefore)} seconds)</span>{' '}{/if}
	{#if sg.display}
		{@const first = sg.words[0].index}
		<button
			type="button"
			class="seg"
			data-idx={first}
			data-state={sg.display.state}
			data-dismissed={dismissed === first ? '' : undefined}
			onkeydown={(e) => {
				if (e.key === 'Escape') dismissed = first;
			}}
			onblur={() => (dismissed = null)}
			onmouseleave={() => (dismissed = null)}
			><Highlight kind={sg.display.kind} announce={false}
				>{#each sg.words as w, i (w.index)}{#if i > 0}{' '}{/if}{@render word(w)}{/each}</Highlight
			><span class="note"
				>{#each sg.marks as m, i (i)}<span class="note-line">{markLine(m)}</span>{/each}</span
			></button
		>
	{:else}
		{@render word(sg.words[0])}
	{/if}
{/snippet}

<div class="mx-auto max-w-6xl px-4 pb-24 sm:px-8 lg:px-16">
	{#if notFound}
		<main class="pt-12">
			<p class="mb-6">There is no session {idParam}.</p>
			<Button href="/">Back to today</Button>
		</main>
	{:else if session === null}
		<main class="pt-12">
			{#if pollError !== null}
				<p class="mb-4 border-l-2 border-accent pl-4">
					{pollError === NETWORK_ERROR
						? 'Could not reach the server.'
						: `Could not load this session: ${pollError}.`} Trying again.
				</p>
			{:else}
				<p class="text-ink-2">Loading the session…</p>
			{/if}
		</main>
	{:else}
		{@const s = session}
		{@const review = s.status === 'done' ? s.review : null}
		{@const shows = s.status === 'done' || s.status === 'coach_pending'}
		<div class="spread" class:single={!shows}>
			<main class="min-w-0 pt-12">
				<p class="dateline">
					<time datetime={s.date}>{longDate(s.date)}</time>
					{#if s.attempt > 1}
						<span>Attempt {s.attempt}</span>
						{#if s.parent_session_id !== null}
							<a href="/sessions/{s.parent_session_id}">See the earlier attempt</a>
						{/if}
					{/if}
				</p>
				<h1 class="topic">{s.topic?.prompt ?? `Session ${s.id}`}</h1>

				{#if pollError !== null}
					<p class="quiet">Lost touch with the server. Trying again.</p>
				{/if}

				{#if PENDING.includes(s.status)}
					<section class="processing" aria-label="Processing">
						<ol class="stages" aria-label="Stages">
							{#each STAGES as stage, i (stage)}
								{@const st = stageState(i, s.status)}
								<li data-state={st}>
									<span class="dot" aria-hidden="true"
										>{#if st === 'done'}<Icon name="check" />{/if}</span
									>
									{stage}
									{#if st === 'done'}<span class="sr-only">(done)</span>{/if}
									{#if st === 'current'}<span class="sr-only">(in progress)</span>{/if}
								</li>
							{/each}
						</ol>
						<p role="status" class="status-line">{STATUS_LINE[s.status]}…</p>
					</section>
				{:else if s.status === 'failed'}
					<section class="notice" aria-label="What happened">
						{#if s.error === 'no_speech'}
							<p>We didn’t hear enough speech to review.</p>
							<Button variant="primary" href="/record">Record again</Button>
						{:else}
							<p>Something went wrong while transcribing. Your recording is kept.</p>
							<Button onclick={retry} disabled={retrying}>Retry</Button>
						{/if}
					</section>
				{:else if s.status === 'coach_pending'}
					<section class="notice" aria-label="Review pending">
						<p>
							The coach couldn’t review this yet ({COACH_REASON[s.error ?? ''] ??
								'it returned something unusable'}). The marks and numbers below are the analyser’s
							alone.
						</p>
						<Button onclick={retry} disabled={retrying}>Re-run review</Button>
					</section>
				{/if}

				{#if retryError !== null}
					<p class="mt-4 border-l-2 border-accent pl-4">{retryError}</p>
				{/if}

				{#if review}
					<p class="gist">{review.gist}</p>

					<h2 id="h-issues">What to change</h2>
					<ol class="issues" aria-labelledby="h-issues">
						{#each review.issues as issue, i (i)}
							<li>
								<p class="item-title">{issue.title}</p>
								<p class="said"><span class="sr-only">You said: </span>“{issue.quote}”</p>
								<p class="better">
									<Icon name="arrow" class="arrow" /><span
										><span class="sr-only">{'Better: '}</span>{issue.better_version}</span
									>
								</p>
								<p class="why">{issue.why}</p>
								{#if canHear(issue)}
									<Button variant="quiet" onclick={() => hear(issue)}>Hear it</Button>
								{/if}
							</li>
						{/each}
					</ol>

					{#if review.strengths.length > 0}
						<h2 id="h-strengths">Strengths</h2>
						<ul class="plain items" aria-labelledby="h-strengths">
							{#each review.strengths as st, i (i)}
								<li>
									<p class="item-title">{st.title}</p>
									{#if st.quote}<p class="said">“{st.quote}”</p>{/if}
									<p class="why">{st.note}</p>
								</li>
							{/each}
						</ul>
					{/if}

					{#if review.progress.trim()}
						<h2>Progress</h2>
						<p class="prose">{review.progress}</p>
					{/if}

					{#if review.suggestions.length > 0}
						<h2 id="h-try">Words to try</h2>
						<ul class="plain suggestions" aria-labelledby="h-try">
							{#each review.suggestions as sg, i (i)}
								<li>
									<span class="was">{sg.original}</span>
									<Icon name="arrow" class="arrow" /><span class="sr-only">try</span>
									<span>{sg.suggested}</span>
								</li>
							{/each}
						</ul>
					{/if}
				{/if}

				{#if shows && numbers}
					<div class="numbers" role="group" aria-label="Numbers">
						<dl>
							<div>
								<dt>Duration</dt>
								<dd>{numbers.duration === null ? '—' : mmss(numbers.duration)}</dd>
							</div>
							<div>
								<dt>Words per min</dt>
								<dd>{numbers.wpm === null ? '—' : Math.round(numbers.wpm)}</dd>
							</div>
							<div>
								<dt>{numbers.fillersLabel}</dt>
								<dd>{numbers.fillers === null ? '—' : fixed1(numbers.fillers)}</dd>
							</div>
							<div>
								<dt>Longest pause</dt>
								<dd>{numbers.pause === null ? '—' : `${fixed1(numbers.pause)} s`}</dd>
							</div>
						</dl>
					</div>
				{/if}

				{#if shows && s.transcript}
					<h2>Your words</h2>
					<div class="player">
						{#if audioState === 'ready' && audioUrl}
							<audio
								controls
								preload="auto"
								src={audioUrl}
								bind:this={audioEl}
								aria-label="Your recording"
							></audio>
							<p class="quiet">Click any word to hear it from there.</p>
						{:else if audioState === 'missing'}
							<p class="quiet">No recording is stored for this session, so playback is off.</p>
						{:else if audioState === 'error'}
							<p class="quiet">The recording could not be loaded, so playback is off.</p>
						{/if}
						{#if hasRejected}
							<label class="toggle">
								<input type="checkbox" bind:checked={showRejected} />
								Show dismissed marks
							</label>
						{/if}
					</div>
					<!-- The click is delegated from every word. Keyboard users reach each mark
					     as a button, and the recording through its own controls. -->
					<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
					<div
						class="transcript"
						class:playable
						data-testid="transcript"
						bind:this={transcriptEl}
						onclick={onTranscriptClick}
					>
						{#each segs as sg, i (i)}{#if i > 0}{' '}{/if}{@render segment(sg)}{/each}
					</div>
				{/if}

				{#if s.status === 'done'}
					<div class="actions">
						<Button variant="primary" href="/record?parent={s.id}">Try again</Button>
						<Button variant="quiet" href="/">Back to today</Button>
					</div>
				{:else if !PENDING.includes(s.status)}
					<div class="actions">
						<Button variant="quiet" href="/">Back to today</Button>
					</div>
				{/if}
			</main>

			{#if shows}
				<aside class="margin" aria-label="Margin notes">
					{#if shownKinds.length > 0}
						<div>
							<p class="lead">How the marks read</p>
							<Legend kinds={shownKinds} />
						</div>
					{/if}
					{#if coachNotes.length > 0}
						<MarginNote lead="From your coach">
							<ul class="plain coach-notes">
								{#each coachNotes as f, i (i)}
									<li>“{f.term}”, {f.verdict === 'rejected' ? 'dismissed' : 'added'}: {f.note}</li>
								{/each}
							</ul>
						</MarginNote>
					{/if}
					{#if review}
						<MarginNote lead="Tomorrow’s focus" title={review.focus_next.title}>
							{review.focus_next.instruction}
						</MarginNote>
						<div role="group" aria-labelledby="rubric-lead">
							<p id="rubric-lead" class="lead">Rubric</p>
							<dl class="rubric">
								{#each RUBRIC as [key, label] (key)}
									<div>
										<dt>{label}</dt>
										<dd>
											<span class="pips" aria-hidden="true"
												>{#each [1, 2, 3, 4, 5] as p (p)}<i class:on={p <= review.rubric[key]}
													></i>{/each}</span
											>
											<span>{review.rubric[key]}/5</span>
										</dd>
									</div>
								{/each}
							</dl>
						</div>
					{/if}
				</aside>
			{/if}
		</div>
	{/if}
</div>

<style>
	.spread {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, var(--margin-col));
		gap: clamp(2rem, 5vw, 4.5rem);
	}
	.spread.single {
		grid-template-columns: minmax(0, 1fr);
	}
	main {
		max-width: var(--measure);
	}
	.margin {
		min-width: 0;
		margin-top: var(--space-8);
		padding-left: var(--space-5);
		border-left: 1px solid var(--line);
		display: grid;
		align-content: start;
		gap: var(--space-6);
	}

	.dateline {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2) var(--space-4);
		color: var(--ink-2);
	}
	.dateline a {
		color: var(--ink);
	}
	.topic {
		margin: var(--space-4) 0 var(--space-6);
		font: 400 var(--step-3) / var(--leading-tight) var(--face-display);
		text-wrap: balance;
	}
	h2 {
		margin: var(--space-7) 0 var(--space-4);
		font: 400 var(--step-2) / 1.2 var(--face-display);
	}
	p {
		margin: 0;
	}
	.quiet {
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	.lead {
		margin: 0 0 var(--space-2);
		font: 600 var(--step--1) / 1.4 var(--face-serif);
		color: var(--ink-2);
	}

	/* Processing */
	.stages {
		list-style: none;
		margin: 0 0 var(--space-4);
		padding: 0;
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-3) var(--space-6);
	}
	.stages li {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		color: var(--ink-3);
	}
	.stages li[data-state='current'],
	.stages li[data-state='done'] {
		color: var(--ink);
	}
	.dot {
		display: inline-grid;
		place-items: center;
		width: 1.1rem;
		height: 1.1rem;
		border-radius: 50%;
		border: 1px solid currentColor;
		font-size: var(--step--2);
	}
	li[data-state='current'] .dot {
		background: var(--ink);
		animation: pulse var(--dur-pulse) var(--ease-out) infinite;
	}
	@keyframes pulse {
		50% {
			opacity: 0.35;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		li[data-state='current'] .dot {
			animation: none;
		}
	}
	.status-line {
		color: var(--ink-2);
	}
	.notice {
		display: grid;
		justify-items: start;
		gap: var(--space-4);
		padding-left: var(--space-4);
		border-left: 2px solid var(--accent);
		margin-bottom: var(--space-6);
	}

	/* The review */
	.gist {
		font: 400 var(--step-3) / 1.35 var(--face-serif);
		text-wrap: pretty;
		margin-bottom: var(--space-7);
	}
	.plain,
	.issues {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.issues,
	.items {
		display: grid;
		gap: var(--space-6);
	}
	.issues li,
	.items li {
		display: grid;
		justify-items: start;
		gap: var(--space-1);
	}
	.item-title {
		font: 600 var(--step-1) / 1.35 var(--face-serif);
	}
	.said {
		font: italic 400 var(--step-1) / 1.5 var(--face-serif);
		color: var(--ink-2);
	}
	.better {
		display: flex;
		gap: var(--space-2);
		font: 400 var(--step-1) / 1.5 var(--face-serif);
	}
	.better :global(.arrow),
	.suggestions :global(.arrow) {
		color: var(--accent);
	}
	.why {
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	.prose {
		font: 400 var(--step-1) / 1.5 var(--face-serif);
	}
	.suggestions {
		display: grid;
		gap: var(--space-2);
		font: 400 var(--step-1) / 1.5 var(--face-serif);
	}
	.suggestions li {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
	}
	.was {
		color: var(--ink-2);
	}
	.numbers dl {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-4) var(--space-7);
		margin: var(--space-7) 0 0;
		padding: var(--space-4) 0;
		border-block: 1px solid var(--line);
	}
	.numbers dt {
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	/* The stats are display figures: Young Serif keeps tabular, lining figures. */
	.numbers dd {
		margin: 0;
		font: 400 var(--step-1) / var(--leading-ui) var(--face-display);
		font-variant-numeric: tabular-nums lining-nums;
	}

	/* The transcript */
	.player {
		display: grid;
		justify-items: start;
		gap: var(--space-2);
		margin-bottom: var(--space-4);
	}
	audio {
		width: 100%;
	}
	.toggle {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		font-size: var(--step--1);
		cursor: pointer;
	}
	.toggle input {
		accent-color: var(--ink);
	}
	.transcript {
		font: 400 var(--step-1) / var(--leading-read) var(--face-serif);
		text-wrap: pretty;
	}
	.transcript.playable :global([data-idx]) {
		cursor: pointer;
	}
	.transcript.playable :global(span[data-idx]:hover) {
		background: color-mix(in oklab, var(--ink) 8%, transparent);
		border-radius: var(--r-sm);
	}
	.nonspeech {
		font-size: var(--step--1);
		color: var(--ink-3);
	}
	.pause {
		font-size: var(--step--2);
		color: var(--ink-3);
	}
	.seg {
		position: relative;
		display: inline;
		font: inherit;
		color: inherit;
		background: none;
		border: 0;
		padding: 0;
		margin: 0;
		text-align: inherit;
		cursor: default;
	}
	.seg[data-state='rejected'] {
		color: var(--ink-2);
	}
	.seg[data-state='rejected'] :global(.hl) {
		text-decoration-color: var(--ink-3);
	}
	/* A mark's note is part of its button's name, so it is read once; it stays in
	   the accessibility tree, visually hidden until hover or keyboard focus. */
	.note {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
		white-space: nowrap;
	}
	.seg:hover .note,
	.seg:focus-visible .note {
		left: 0;
		top: calc(100% + var(--space-1));
		z-index: 10;
		display: grid;
		gap: var(--space-1);
		width: max-content;
		max-width: min(20rem, calc(100vw - 2rem));
		height: auto;
		overflow: visible;
		clip-path: none;
		white-space: normal;
		padding: var(--space-2) var(--space-3);
		background: var(--raised);
		color: var(--ink);
		border: 1px solid var(--border);
		border-radius: var(--r-md);
		font: 400 var(--step--1) / var(--leading-ui) var(--face-serif);
		text-align: left;
	}
	.seg[data-dismissed] .note {
		width: 1px;
		height: 1px;
		padding: 0;
		border: 0;
		overflow: hidden;
		clip-path: inset(50%);
	}
	.note-line {
		display: block;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-3) var(--space-5);
		margin-top: var(--space-7);
	}

	/* The margin */
	.coach-notes {
		display: grid;
		gap: var(--space-2);
	}
	.rubric {
		display: grid;
		gap: var(--space-2);
		margin: 0;
		font-size: var(--step--1);
	}
	.rubric div {
		display: flex;
		justify-content: space-between;
		gap: var(--space-4);
	}
	.rubric dd {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		margin: 0;
		color: var(--ink-2);
	}
	.pips {
		display: flex;
		gap: 3px;
	}
	.pips i {
		width: 0.5rem;
		height: 0.5rem;
		border-radius: 50%;
		border: 1px solid var(--ink-2);
	}
	.pips i.on {
		background: var(--ink);
		border-color: var(--ink);
	}
	@media (max-width: 760px) {
		.spread {
			grid-template-columns: minmax(0, 1fr);
		}
		.margin {
			margin-top: 0;
			padding: var(--space-5) 0 0;
			border-left: 0;
			border-top: 1px solid var(--line);
		}
	}
</style>
