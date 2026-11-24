<script lang="ts">
	import { goto } from '$app/navigation';
	import {
		ApiError,
		getSettings,
		getToday,
		listSessions,
		skipToday,
		type Session,
		type SessionStatus,
		type TodayView
	} from '#lib/api.ts';
	import HealthPanel from '#lib/components/HealthPanel.svelte';
	import { ownsKey } from '#lib/keys.ts';
	import { createHealth, NETWORK_ERROR } from '#lib/health.svelte.ts';
	import Button from '#lib/ui/Button.svelte';
	import MarginNote from '#lib/ui/MarginNote.svelte';
	import Tag from '#lib/ui/Tag.svelte';
	import { mmss } from '#lib/ui/kinds.ts';
	import { generations } from '#lib/today/latest.ts';
	import { groupTakes } from '#lib/today/takes.ts';

	const health = createHealth();

	let today = $state<TodayView | null>(null);
	let todayError = $state<string | null>(null);
	/** Done sessions so far; today's entry is the next one. */
	let doneCount = $state<number | null>(null);
	/** null until settings load, and when they fail: Prep then stays hidden. */
	let prepSeconds = $state<number | null>(null);
	let skipping = $state(false);
	let skipError = $state<string | null>(null);

	function message(e: unknown): string {
		if (e instanceof ApiError) return e.code;
		if (e instanceof TypeError) return NETWORK_ERROR;
		return e instanceof Error ? e.message : String(e);
	}

	// Loading and skipping both replace `today`; only the newest answer lands.
	const gens = generations();

	async function loadToday() {
		const current = gens.next();
		todayError = null;
		try {
			const next = await getToday();
			if (current()) today = next;
		} catch (e) {
			if (current()) todayError = message(e);
		}
	}

	$effect(() => {
		loadToday();
		listSessions({ status: 'done', per_page: 1 }).then(
			(list) => (doneCount = list.total),
			() => (doneCount = null)
		);
		getSettings().then(
			(s) => (prepSeconds = s.settings.prep_seconds),
			() => (prepSeconds = null)
		);
		return gens.stop;
	});

	async function skip() {
		const current = gens.next();
		skipping = true;
		skipError = null;
		try {
			const next = await skipToday();
			if (current()) today = next;
		} catch (e) {
			if (current()) skipError = message(e);
		} finally {
			skipping = false;
		}
	}

	const canStart = $derived(health.canRecord && today !== null);
	const showPanel = $derived(health.report !== null && !health.canRecord);
	const takes = $derived(today === null ? [] : groupTakes(today.sessions_today));

	/** "Tuesday 24 November", read as a local date (a bare ISO date parses as UTC). */
	function longDate(iso: string): string {
		const [y, m, d] = iso.split('-').map(Number);
		return new Date(y, m - 1, d).toLocaleDateString('en-GB', {
			weekday: 'long',
			day: 'numeric',
			month: 'long'
		});
	}

	/** Each format as a noun phrase; an unknown one falls back to its words. */
	const FORMAT_PHRASE: Record<string, string> = {
		opinion: 'An opinion',
		story: 'A story',
		explain: 'An explanation',
		describe: 'A description',
		argue: 'An argument',
		compare: 'A comparison',
		hypothetical: 'A hypothetical'
	};
	/** Domains whose underscore joins two subjects; the rest read with a space. */
	const DOMAIN_WORDS: Record<string, string> = {
		arts_culture: 'arts and culture',
		business_economics: 'business and economics',
		nature_environment: 'nature and environment'
	};

	/** "An opinion, on philosophy"; "An explanation, on arts and culture". */
	function meta(format: string, domain: string): string {
		const f = format.replaceAll('_', ' ');
		const phrase = FORMAT_PHRASE[format] ?? `${/^[aeiou]/i.test(f) ? 'An' : 'A'} ${f}`;
		return `${phrase}, on ${DOMAIN_WORDS[domain] ?? domain.replaceAll('_', ' ')}`;
	}

	const STATUS: Record<SessionStatus, { label: string; tone: 'neutral' | 'ok' | 'fail' }> = {
		recorded: { label: 'Recorded', tone: 'neutral' },
		transcribing: { label: 'Transcribing', tone: 'neutral' },
		analysing: { label: 'Analysing', tone: 'neutral' },
		done: { label: 'Done', tone: 'ok' },
		coach_pending: { label: 'Review pending', tone: 'neutral' },
		failed: { label: 'Failed', tone: 'fail' }
	};

	function clock(iso: string): string {
		const t = new Date(iso);
		return Number.isNaN(t.getTime())
			? ''
			: t.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
	}

	/** Space presses Start speaking, unless focus is somewhere that uses Space itself. */
	function onkeydown(e: KeyboardEvent) {
		if (e.key !== ' ' || e.repeat || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
		if (ownsKey(e.target, e.key) || !canStart) return;
		e.preventDefault();
		goto('/record');
	}
</script>

<svelte:window {onkeydown} />

{#snippet take(s: Session, label: string)}
	<a href="/sessions/{s.id}">
		<span class="when"
			><span class="label">{label}</span>
			{#if clock(s.created_at)}<span>{clock(s.created_at)}</span>{/if}</span
		>
		<Tag tone={STATUS[s.status].tone}>{STATUS[s.status].label}</Tag>
	</a>
{/snippet}

<svelte:head>
	<title>Diction Diary</title>
</svelte:head>

<div class="mx-auto max-w-6xl px-4 pb-24 sm:px-8 lg:px-16">
	<div class="spread">
		<main class="min-w-0 pt-12">
			<!-- The page's own heading comes first, so the health panel's and the
			     topic's headings sit under it whatever loads first. -->
			<h1 class="sr-only">Today</h1>
			{#if health.error !== null}
				<p class="mb-6 border-l-2 border-accent pl-4">
					{#if health.error === NETWORK_ERROR}
						Could not reach the server.
					{:else}
						The server could not check health: {health.error}
					{/if}
				</p>
			{/if}

			{#if showPanel && health.report !== null}
				<section class="mb-10" aria-labelledby="getting-ready">
					<h2 id="getting-ready" class="mb-3 font-display text-step-3">Getting ready</h2>
					<p class="mb-5 text-ink-2">Recording is off until these checks pass.</p>
					{#if health.modelProgress !== null}
						<p class="mb-5 grid max-w-prose gap-2">
							<span>Downloading the speech model: {health.modelProgress}%</span>
							<progress
								class="download"
								max="100"
								value={health.modelProgress}
								aria-label="Speech model download"
							></progress>
						</p>
					{/if}
					<HealthPanel
						report={health.report}
						modelState={health.modelState}
						onretrymodel={() => health.retryModel()}
					/>
					{#if health.modelRetryError !== null && health.modelState === 'error'}
						<p class="mt-4 border-l-2 border-accent pl-4">
							Could not restart the model load: {health.modelRetryError}
						</p>
					{/if}
				</section>
			{/if}

			{#if health.error !== null || showPanel}
				<div class="mb-10">
					<Button onclick={() => health.recheck()}>Re-check</Button>
				</div>
			{/if}

			{#if today === null}
				{#if todayError !== null}
					<p class="mb-4 border-l-2 border-accent pl-4">
						{todayError === NETWORK_ERROR
							? 'Could not reach the server.'
							: `Could not load today’s topic: ${todayError}`}
					</p>
					<Button onclick={loadToday}>Try again</Button>
				{:else}
					<p class="text-ink-2">Loading today’s topic…</p>
				{/if}
			{:else}
				<p class="dateline">
					<time datetime={today.date}>{longDate(today.date)}</time>
					{#if doneCount !== null}<span>Entry {doneCount + 1}</span>{/if}
				</p>
				<h2 class="topic">{today.topic.prompt}</h2>
				<p class="meta">{meta(today.topic.format, today.topic.domain)}</p>

				{#if today.topic.familiarity === 'new' && today.topic.primer}
					<div class="primer">
						<MarginNote lead="New to you">{today.topic.primer}</MarginNote>
					</div>
				{/if}

				<div class="actions">
					{#if prepSeconds !== null && prepSeconds > 0}
						<Button href="/record?prep=1" disabled={!canStart}
							>Prep first ({mmss(prepSeconds)})</Button
						>
					{/if}
					<Button variant="primary" href="/record" disabled={!canStart}>Start speaking</Button>
					<Button variant="quiet" onclick={skip} disabled={skipping}>Skip this topic</Button>
					{#if canStart}<span class="hint"><kbd>Space</kbd> to start speaking</span>{/if}
				</div>
				{#if skipError !== null}
					<p class="mt-4 border-l-2 border-accent pl-4">Could not skip the topic: {skipError}</p>
				{/if}

				{#if health.coachWarning}
					<p class="mt-6 text-step--1 text-ink-2">
						Reviews will wait until Claude is signed in: run <code>claude auth login</code>.
					</p>
				{/if}
			{/if}
		</main>

		<aside class="margin" aria-label="Margin notes">
			{#if today !== null}
				{#if today.last_focus}
					<MarginNote lead="Yesterday’s focus" title={today.last_focus.title}>
						{today.last_focus.instruction}
					</MarginNote>
				{/if}

				<div class="streak">
					{#if today.streak.current > 0}
						<p class="m-0">
							<span class="big">{today.streak.current}</span>
							{today.streak.current === 1 ? 'day running' : 'days running'}
						</p>
					{:else}
						<p class="m-0">No streak yet.</p>
					{/if}
					{#if today.streak.longest > 0}
						<p class="best m-0">best <span>{today.streak.longest}</span></p>
					{/if}
				</div>

				{#if takes.length > 0}
					<div>
						<p id="today-sessions" class="lead">Today’s sessions</p>
						<ul class="sessions" aria-labelledby="today-sessions">
							{#each takes as g, i (g.head.id)}
								<li>
									{@render take(g.head, `Take ${i + 1}`)}
									{#if g.retries.length > 0}
										<ul class="sessions retries">
											{#each g.retries as r, j (r.id)}
												<li>{@render take(r, j === 0 ? 'Retry' : `Retry ${j + 1}`)}</li>
											{/each}
										</ul>
									{/if}
								</li>
							{/each}
						</ul>
					</div>
				{/if}
			{/if}
		</aside>
	</div>
</div>

<style>
	.spread {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, var(--margin-col));
		gap: clamp(2rem, 5vw, 4.5rem);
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
	kbd,
	code {
		font: 400 var(--step--1) / 1 var(--face-serif);
		color: var(--ink);
	}
	kbd {
		border: 1px solid var(--line);
		border-bottom-width: 2px;
		border-radius: var(--r-sm);
		padding: 0.15rem 0.35rem;
	}
	.dateline {
		display: flex;
		gap: var(--space-4);
		margin: 0;
		color: var(--ink-2);
	}
	.topic {
		margin: var(--space-4) 0 var(--space-5);
		max-width: var(--measure);
		font: 400 var(--step-5) / var(--leading-tight) var(--face-display);
		text-wrap: balance;
	}
	.meta {
		margin: 0;
		font: 400 var(--step-1) / 1.4 var(--face-serif);
		color: var(--ink-2);
	}
	.primer {
		margin-top: var(--space-5);
		max-width: var(--measure);
		padding-left: var(--space-4);
		border-left: 2px solid var(--line);
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-3) var(--space-5);
		margin-top: var(--space-7);
	}
	.hint {
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	.download {
		width: 100%;
		accent-color: var(--ink);
	}
	.streak {
		color: var(--ink-2);
	}
	/* Big numbers are display figures, which keep tabular and lining figures;
	   Newsreader's own are proportional, so the small ones stay in the text face. */
	.big {
		font-family: var(--face-display);
		font-size: var(--step-3);
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink);
		margin-right: 0.15rem;
	}
	.best {
		font-size: var(--step--1);
	}
	.lead {
		margin: 0 0 var(--space-2);
		font: 600 var(--step--1) / 1.4 var(--face-serif);
		color: var(--ink-2);
	}
	.sessions {
		list-style: none;
		margin: 0;
		padding: 0;
		display: grid;
		gap: var(--space-3);
	}
	/* The tags are a right-hand status column. A long one ("Review pending")
	   does not fit the margin beside the attempt and time, so it drops to its
	   own line, still on the right; the attempt and time never split. */
	.sessions a {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-3);
		color: var(--ink);
		text-decoration: none;
		font-size: var(--step--1);
	}
	.when {
		display: inline-flex;
		gap: var(--space-3);
		white-space: nowrap;
	}
	/* Retries hang under their first take, indented: the chain reads as one take
	   and its second goes. */
	.retries {
		margin-top: var(--space-2);
		padding-inline-start: var(--space-4);
		gap: var(--space-2);
	}
	.sessions a > :global(.tag) {
		margin-inline-start: auto;
	}
	.sessions a:hover .label {
		text-decoration: underline;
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
