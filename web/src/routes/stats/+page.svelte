<script lang="ts">
	import { untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { getStats, type Stats, type StatsRange } from '#lib/api.ts';
	import { message, NETWORK_ERROR } from '#lib/errors.ts';
	import { day, domainLabel, localDate, words } from '#lib/labels.ts';
	import { generations } from '#lib/today/latest.ts';
	import Button from '#lib/ui/Button.svelte';
	import Chart from '#lib/ui/Chart.svelte';
	import Tag from '#lib/ui/Tag.svelte';
	import { calendar, KIND_DASH, rubricBars, term, trend, type TrendSeries } from './charts.ts';

	const RANGES: { value: StatsRange; label: string; days: number | null }[] = [
		{ value: '2w', label: '2 weeks', days: 13 },
		{ value: '3m', label: '3 months', days: 90 },
		{ value: 'all', label: 'All time', days: null }
	];
	const DEFAULT: StatsRange = '3m';

	/** The URL's range, or the default for a missing or unknown one. */
	const parse = (p: Pick<URLSearchParams, 'get'>): StatsRange =>
		RANGES.find((r) => r.value === p.get('range'))?.value ?? DEFAULT;

	let range = $state<StatsRange>(parse(page.url.searchParams));

	// A link to /stats (the nav, back and forward) changes the URL under the page.
	$effect(() => {
		const next = parse(page.url.searchParams);
		if (next !== untrack(() => range)) range = next;
	});

	function choose(r: StatsRange) {
		if (r === range) return;
		range = r;
		goto(r === DEFAULT ? '/stats' : `/stats?range=${r}`, { replace: true, reset: false });
	}

	let stats = $state<Stats | null>(null);
	let loading = $state(false);
	let error = $state<string | null>(null);
	const gens = generations();

	async function load(r: StatsRange) {
		const current = gens.next();
		loading = true;
		error = null;
		try {
			const next = await getStats(r);
			if (current()) stats = next;
		} catch (e) {
			if (current()) {
				error =
					message(e) === NETWORK_ERROR
						? 'Could not reach the server.'
						: 'Could not load your stats.';
				// Another range's figures would read as this one's: show only the error.
				if (stats !== null && stats.range !== r) stats = null;
			}
		} finally {
			if (current()) loading = false;
		}
	}

	$effect(() => {
		const r = range;
		untrack(() => load(r));
	});
	$effect(() => gens.stop);

	// Overview

	/** The calendar's first day: the range's start, or the first session for all time. */
	function calendarStart(s: Stats): string {
		const days = RANGES.find((r) => r.value === s.range)?.days ?? null;
		if (days === null) return s.overview.calendar[0]?.date ?? s.today;
		const d = localDate(s.today);
		d.setDate(d.getDate() - days);
		return [d.getFullYear(), d.getMonth() + 1, d.getDate()]
			.map((v) => String(v).padStart(2, '0'))
			.join('-');
	}
	const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

	// Trends

	type Metric = {
		key: string;
		title: string;
		/** The name in a change note: "Fillers/min down 38%…". */
		short: string;
		empty: string;
		digits: number;
		/** A bounded 1–5 score: its y scale, and its change reads as a movement. */
		scale?: { domain: number[]; ticks: number[] };
	};
	const reviewed = (title: string) => `${title} is charted after your first reviewed session.`;
	const rubric = (dim: string): Metric => ({
		key: `rubric_${dim}`,
		title: words(dim),
		short: words(dim),
		empty: reviewed(words(dim)),
		digits: 1,
		scale: { domain: [1, 5], ticks: [1, 3, 5] }
	});
	const METRICS: Metric[] = [
		{
			key: 'wpm',
			title: 'Words per minute',
			short: 'Words per minute',
			empty: 'Words per minute are charted after your first session.',
			digits: 0
		},
		{
			key: 'pauses_gt_1s',
			title: 'Pauses over 1 second',
			short: 'Pauses over 1 second',
			empty: 'Pauses over 1 second are charted after your first session.',
			digits: 1
		},
		{
			key: 'hedges_per_min',
			title: 'Hedges per minute',
			short: 'Hedges/min',
			empty: 'Hedges per minute are charted after your first session.',
			digits: 1
		},
		{
			key: 'mtld',
			title: 'Vocabulary range (MTLD)',
			short: 'MTLD',
			empty: 'Vocabulary range is charted after your first session.',
			digits: 0
		}
	];
	const RUBRIC = ['clarity', 'structure', 'concision', 'vocabulary', 'confidence', 'fluency'].map(
		rubric
	);

	const fmt = (v: number, digits: number) => v.toFixed(digits);

	/** "Fillers/min down 38% since your first sessions": the mean of the first five
	 * against the latest five. Never a percentage of zero. A bounded score moves
	 * instead: "Clarity from 2.5 to 4.4 since your first sessions". */
	function changeNote(
		name: string,
		c: { first: number; last: number } | undefined,
		digits: number,
		bounded = false
	) {
		if (c === undefined) return null;
		const since = 'since your first sessions';
		if (bounded) {
			const [from, to] = [fmt(c.first, digits), fmt(c.last, digits)];
			return from === to ? `${name} unchanged ${since}` : `${name} from ${from} to ${to} ${since}`;
		}
		if (c.first === 0)
			return c.last === 0
				? `${name} unchanged ${since}`
				: `${name} up from 0 to ${fmt(c.last, digits)} ${since}`;
		const pct = Math.round(((c.last - c.first) / Math.abs(c.first)) * 100);
		if (pct === 0) return `${name} unchanged ${since}`;
		return `${name} ${pct < 0 ? 'down' : 'up'} ${Math.abs(pct)}% ${since}`;
	}

	const series = (s: Stats, key: string) => s.trends.series[key] ?? [];
	const latest = (s: Stats, key: string) => series(s, key).at(-1)?.mean7 ?? null;

	// Fillers and crutch words

	const TOP_TERMS = 6;
	const totalOf = (t: Stats['fillers']['terms'][number]) =>
		t.points.reduce((n, p) => n + p.count, 0);
	/** The shared y top for the term charts, so they compare. */
	const termMax = (s: Stats) =>
		Math.max(
			0,
			...s.fillers.terms.slice(0, TOP_TERMS).flatMap((t) => t.points.map((p) => p.per_min ?? 0))
		);
	const TURNOVER_MIN = 10;

	// Vocabulary

	/** Top terms only: the tail is single words leaned on a few times each. */
	const OVERUSED_LIMIT = 8;
	const SUGGESTION_LIMIT = 8;
	/** One line per suggested word: the earliest time it was suggested counts its
	 * uses over the longest stretch. Most used first. */
	function adoption(s: Stats) {
		const byWord = new Map<string, Stats['vocabulary']['suggestions'][number]>();
		for (const x of s.vocabulary.suggestions) {
			const seen = byWord.get(x.suggested);
			if (!seen || x.suggested_on < seen.suggested_on) byWord.set(x.suggested, x);
		}
		return [...byWord.values()].sort(
			(a, b) =>
				b.adopted_count - a.adopted_count ||
				b.suggested_on.localeCompare(a.suggested_on) ||
				a.suggested.localeCompare(b.suggested)
		);
	}
	const used = (n: number) =>
		n === 0 ? 'not used since' : n === 1 ? 'used once since' : `used ${n} times since`;

	// Focus

	const VERDICT: Record<string, { label: string; tone: 'ok' | 'neutral' | 'fail' }> = {
		yes: { label: 'Followed', tone: 'ok' },
		partly: { label: 'Partly followed', tone: 'neutral' },
		// A missed focus is not a failure: the habit never scolds (PRODUCT.md).
		no: { label: 'Not followed', tone: 'neutral' },
		'n/a': { label: 'Didn’t apply', tone: 'neutral' }
	};
	const PENDING = { label: 'Not judged yet', tone: 'neutral' as const };
	const FOCUS_LIMIT = 8;
	let allFocus = $state(false);

	// By format and domain

	function bars(rows: Stats['by_format'], label: (k: string) => string) {
		return rows.flatMap((r) => {
			const v = Object.values(r.rubric).filter((x): x is number => typeof x === 'number');
			return v.length === 0
				? []
				: [
						{
							label: label(r.key),
							mean: v.reduce((a, b) => a + b, 0) / v.length,
							sessions: r.sessions
						}
					];
		});
	}
</script>

<svelte:head>
	<title>Stats · Diction Diary</title>
</svelte:head>

{#snippet none(why: string)}<span aria-hidden="true">—</span><span class="sr-only">{why}</span
	>{/snippet}

{#snippet multiple(m: Metric, lines: TrendSeries[], note: string | null, value: number | null)}
	<figure class="multiple">
		<figcaption>
			<h3>{m.title}</h3>
			<p class="figure">
				{#if value !== null}{fmt(value, m.digits)}{:else}{@render none('no sessions yet')}{/if}
			</p>
			{#if value !== null}<p class="unit">latest 7-session average</p>{/if}
		</figcaption>
		<Chart
			label="{m.title}, session by session, with a 7-session average"
			empty={lines.every((l) => l.points.length === 0) ? m.empty : undefined}
			render={(o) => trend(lines, o, m.scale)}
		/>
		{#if note}<p class="note">{note}</p>{/if}
	</figure>
{/snippet}

<main class="mx-auto max-w-6xl px-4 pb-24 sm:px-8 lg:px-16">
	<header class="head">
		<h1 class="font-display text-step-5 leading-tight">Stats</h1>
		<div class="ranges" role="group" aria-label="Range">
			{#each RANGES as r (r.value)}
				<button type="button" aria-pressed={range === r.value} onclick={() => choose(r.value)}
					>{r.label}</button
				>
			{/each}
		</div>
	</header>

	{#if error !== null}
		<div class="mb-6 flex flex-wrap items-center gap-x-5 gap-y-3">
			<p class="notice m-0">{error}</p>
			<Button onclick={() => load(range)}>Try again</Button>
		</div>
	{/if}

	{#if stats === null}
		{#if error === null}<p class="text-ink-2">Loading your stats…</p>{/if}
	{:else}
		{@const s = stats}
		{@const confirmed = series(s, 'llm_fillers_confirmed_per_min')}
		{@const candidates = series(s, 'fillers_candidate_per_min')}
		{@const fillersNote = changeNote(
			'Fillers/min',
			s.trends.change.llm_fillers_confirmed_per_min ?? s.trends.change.fillers_candidate_per_min,
			1
		)}
		{@const top = s.fillers.terms.slice(0, TOP_TERMS)}
		{@const rest = s.fillers.terms.slice(TOP_TERMS)}
		{@const adopted = adoption(s)}
		{@const focus = [...s.focus.items].reverse()}
		{@const formats = bars(s.by_format, words)}
		{@const domains = bars(s.by_domain, domainLabel)}
		<div class="sections" aria-busy={loading}>
			<section aria-labelledby="overview">
				<h2 id="overview">Overview</h2>
				<dl class="numbers">
					<div>
						<dt>Current streak</dt>
						<dd>{plural(s.overview.current_streak, 'day', 'days')}</dd>
					</div>
					<div>
						<dt>Longest streak</dt>
						<dd>{plural(s.overview.longest_streak, 'day', 'days')}</dd>
					</div>
					<div>
						<dt>Sessions</dt>
						<dd>{s.overview.total_sessions}</dd>
					</div>
					<div>
						<dt>Minutes spoken</dt>
						<dd>{Math.round(s.overview.total_minutes)}</dd>
					</div>
				</dl>
				<p class="caption">Streaks count all your days; the rest counts this range.</p>
				<Chart
					label="Calendar of the days you practised, darker for more sessions"
					empty={s.overview.calendar.length === 0
						? 'Your practice calendar fills in as you finish sessions.'
						: undefined}
					render={(o) => calendar(s.overview.calendar, calendarStart(s), s.today, o)}
				/>
			</section>

			<section aria-labelledby="trends">
				<h2 id="trends">Trends</h2>
				{#if Object.keys(s.trends.change).length === 0}
					<p class="teach">
						Each chart notes how far it has moved once it has six sessions, comparing your first
						five with your latest five.
					</p>
				{/if}
				<div class="grid">
					<figure class="multiple">
						<figcaption>
							<h3>Fillers per minute</h3>
							<p class="figure">
								{#if confirmed.length > 0}{fmt(
										confirmed.at(-1)!.mean7,
										1
									)}{:else if candidates.length > 0}{fmt(
										candidates.at(-1)!.mean7,
										1
									)}{:else}{@render none('no sessions yet')}{/if}
							</p>
							{#if confirmed.length > 0 || candidates.length > 0}
								<p class="unit">
									latest 7-session average, {confirmed.length > 0 ? 'confirmed' : 'candidates'}
								</p>
							{/if}
						</figcaption>
						<Chart
							label="Fillers per minute, session by session: candidates the analyser found and fillers the coach confirmed, each with a 7-session average"
							empty={confirmed.length === 0 && candidates.length === 0
								? 'Fillers per minute are charted after your first session: what the analyser finds, and what the coach confirms.'
								: undefined}
							render={(o) =>
								trend(
									[
										{ name: 'candidates', points: candidates, secondary: true },
										{ name: 'confirmed', points: confirmed }
									],
									o
								)}
						/>
						{#if confirmed.length > 0 || candidates.length > 0}
							<p class="key">
								<span class="swatch"
									><svg viewBox="0 0 24 6" aria-hidden="true"
										><line x1="0" y1="3" x2="24" y2="3" /></svg
									>
									confirmed by the coach</span
								>
								<span class="swatch dashed"
									><svg viewBox="0 0 24 6" aria-hidden="true"
										><line x1="0" y1="3" x2="24" y2="3" /></svg
									>
									candidates the analyser found</span
								>
							</p>
						{/if}
						{#if fillersNote}<p class="note">{fillersNote}</p>{/if}
					</figure>
					{#each METRICS as m (m.key)}
						{@render multiple(
							m,
							[{ name: m.key, points: series(s, m.key) }],
							changeNote(m.short, s.trends.change[m.key], m.digits),
							latest(s, m.key)
						)}
					{/each}
				</div>
				<h3 class="sub">Rubric, scored 1 to 5 by the coach</h3>
				<div class="grid">
					{#each RUBRIC as m (m.key)}
						{@render multiple(
							m,
							[{ name: m.key, points: series(s, m.key) }],
							changeNote(m.short, s.trends.change[m.key], m.digits, true),
							latest(s, m.key)
						)}
					{/each}
				</div>
			</section>

			<section aria-labelledby="fillers">
				<h2 id="fillers">Fillers and crutch words</h2>
				{#if top.length === 0}
					<p class="teach">
						Your fillers and hedges are charted here, word by word, after your first session.
					</p>
				{:else}
					<p class="caption">Uses per minute in each session, on one scale.</p>
					<div class="grid">
						<!-- Keyed by kind and term: a filler and a hedge can share a term. -->
						{#each top as t (`${t.kind}:${t.term}`)}
							<figure class="multiple">
								<figcaption class="term-head">
									<h3>{t.term}</h3>
									<span class="kind">
										<svg viewBox="0 0 24 6" aria-hidden="true"
											><line
												x1="1"
												y1="3"
												x2="23"
												y2="3"
												style:stroke="var(--k-{t.kind}, var(--ink))"
												stroke-dasharray={KIND_DASH[t.kind]}
											/></svg
										>{t.kind}</span
									>
									<span class="count">{plural(totalOf(t), 'time', 'times')}</span>
								</figcaption>
								<Chart
									label="{t.term}, uses per minute in each session"
									render={(o) => term(t.points, t.kind, termMax(s), o)}
								/>
							</figure>
						{/each}
					</div>
					{#if rest.length > 0}
						<p class="caption also">
							Also heard: {rest.map((t) => `${t.term} (${totalOf(t)})`).join(', ')}.
						</p>
					{/if}
				{/if}

				<div class="pair">
					{#if s.overview.total_sessions < TURNOVER_MIN}
						<p class="teach">
							Retired and rising words appear after 10 sessions: we compare your first five with
							your latest five.
						</p>
					{:else}
						<div>
							<h3 id="retired">Retired</h3>
							{#if s.fillers.retired.length === 0}
								<p class="teach">No word has dropped out of your first five sessions yet.</p>
							{:else}
								<ul class="terms" aria-labelledby="retired">
									{#each s.fillers.retired as e (`${e.kind}:${e.term}`)}
										<li>
											<span class="word">{e.term}</span>
											<span class="detail"
												>{e.before} in your first five sessions, none in your latest five</span
											>
										</li>
									{/each}
								</ul>
							{/if}
						</div>
						<div>
							<h3 id="rising">Rising</h3>
							{#if s.fillers.rising.length === 0}
								<p class="teach">
									No new filler or hedge has crept into your latest five sessions.
								</p>
							{:else}
								<ul class="terms" aria-labelledby="rising">
									{#each s.fillers.rising as e (`${e.kind}:${e.term}`)}
										<li>
											<span class="word">{e.term}</span>
											<span class="detail"
												>none in your first five sessions, {e.after} in your latest five</span
											>
										</li>
									{/each}
								</ul>
							{/if}
						</div>
					{/if}
				</div>
			</section>

			<section aria-labelledby="vocabulary">
				<h2 id="vocabulary">Vocabulary</h2>
				<div class="three">
					<div>
						<h3 id="first-words">First-time words</h3>
						{#if s.vocabulary.first_time_words.length === 0}
							<p class="teach">
								Rare words are listed here the first time you use them, newest first.
							</p>
						{:else}
							<ul class="words" aria-labelledby="first-words">
								{#each s.vocabulary.first_time_words as w (w.word)}
									<li>
										<a href="/sessions/{w.session_id}">{w.word}</a>
										<time datetime={w.date}>{day(w.date, { year: false })}</time>
									</li>
								{/each}
							</ul>
						{/if}
					</div>
					<div>
						<h3 id="overused">Overused</h3>
						{#if s.vocabulary.overused.length === 0}
							<p class="teach">Words you lean on in three or more sessions are listed here.</p>
						{:else}
							<ul class="terms" aria-labelledby="overused">
								{#each s.vocabulary.overused.slice(0, OVERUSED_LIMIT) as e (e.term)}
									<li>
										<span class="word">{e.term}</span>
										<span class="detail">in {plural(e.sessions, 'session', 'sessions')}</span>
									</li>
								{/each}
							</ul>
							{#if s.vocabulary.overused.length > OVERUSED_LIMIT}
								<p class="caption">
									The {OVERUSED_LIMIT} most frequent of {s.vocabulary.overused.length}.
								</p>
							{/if}
						{/if}
					</div>
					<div>
						<h3 id="suggestions">Suggested words</h3>
						{#if adopted.length === 0}
							<p class="teach">
								When the coach suggests a word, this tracks whether you use it afterwards.
							</p>
						{:else}
							<ul class="lines" aria-labelledby="suggestions">
								{#each adopted.slice(0, SUGGESTION_LIMIT) as x (x.suggested)}
									<li>
										Suggested ‘<span class="word">{x.suggested}</span>’ for ‘{x.original}’ on
										{day(x.suggested_on, { year: false })}, {used(x.adopted_count)}.
									</li>
								{/each}
							</ul>
							{#if adopted.length > SUGGESTION_LIMIT}
								<p class="caption">
									The {SUGGESTION_LIMIT} you used most, of {adopted.length} suggested words.
								</p>
							{/if}
						{/if}
					</div>
				</div>
			</section>

			<section aria-labelledby="focus">
				<h2 id="focus">Focus tracker</h2>
				<dl class="numbers">
					<div>
						<dt>Follow-through</dt>
						<dd>
							{#if s.focus.rate !== null}{Math.round(s.focus.rate * 100)}%{:else}{@render none(
									'no judged focus yet'
								)}{/if}
						</dd>
					</div>
				</dl>
				<p class="caption">
					Each focus is judged by the next review: followed counts in full, partly counts half.
				</p>
				{#if focus.length === 0}
					<p class="teach">
						Each review sets a focus for next time. They are listed here with whether the next
						session followed it.
					</p>
				{:else}
					<ul class="focus" aria-label="Focuses, newest first">
						{#each allFocus ? focus : focus.slice(0, FOCUS_LIMIT) as f (f.session_id)}
							{@const v = f.verdict === null ? PENDING : VERDICT[f.verdict]}
							<li>
								<time datetime={f.date}>{day(f.date, { year: false })}</time>
								<div>
									<p class="title"><a href="/sessions/{f.session_id}">{f.title}</a></p>
									<p class="detail">{f.instruction}</p>
								</div>
								<Tag tone={v.tone}>{v.label}</Tag>
							</li>
						{/each}
					</ul>
					{#if focus.length > FOCUS_LIMIT}
						<Button variant="quiet" onclick={() => (allFocus = !allFocus)}
							>{allFocus ? 'Show the latest 8' : `Show all ${focus.length}`}</Button
						>
					{/if}
				{/if}
			</section>

			<section aria-labelledby="by">
				<h2 id="by">By format and domain</h2>
				<p class="caption">The mean of the six rubric scores, 1 to 5.</p>
				<div class="pair">
					<div>
						<h3>By format</h3>
						<Chart
							label="Mean rubric score by topic format"
							empty={formats.length === 0
								? 'Mean rubric scores per format appear after your first reviewed session.'
								: undefined}
							render={(o) => rubricBars(formats, o)}
						/>
					</div>
					<div>
						<h3>By domain</h3>
						<Chart
							label="Mean rubric score by topic domain"
							empty={domains.length === 0
								? 'Mean rubric scores per domain appear after your first reviewed session.'
								: undefined}
							render={(o) => rubricBars(domains, o)}
						/>
					</div>
				</div>
				<h3 class="sub">Retries</h3>
				{#if s.retry_uplift.mean_delta === null}
					<p class="teach">
						Retry a topic from its feedback page to see how a second take compares with the first.
					</p>
				{:else}
					{@const d = s.retry_uplift.mean_delta}
					{@const shown = Math.abs(d).toFixed(1)}
					<p class="lines">
						Across {plural(s.retry_uplift.pairs, 'retry', 'retries')}, a retry scores
						{shown === '0.0'
							? 'the same as the take before it'
							: `${shown} ${shown === '1.0' ? 'point' : 'points'} ${d > 0 ? 'higher' : 'lower'} than the take before it`},
						on the mean rubric score.
					</p>
				{/if}
			</section>

			<section aria-labelledby="sessions">
				<h2 id="sessions">Every session</h2>
				<p class="lines">
					Each session, sortable and filterable, is in <a href="/history">History</a>.
				</p>
			</section>
		</div>
	{/if}
</main>

<style>
	.head {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-4) var(--space-6);
		margin: var(--space-7) 0 var(--space-6);
	}
	.head h1 {
		margin: 0;
	}
	/* The theme toggle's segmented treatment. */
	.ranges {
		display: inline-flex;
		gap: 2px;
		padding: 2px;
		border: 1px solid var(--line);
		border-radius: var(--r-pill);
	}
	.ranges button {
		font: 400 var(--step--1) / 1 var(--face-serif);
		color: var(--ink-2);
		background: none;
		border: 0;
		border-radius: var(--r-pill);
		padding: var(--space-2) var(--space-4);
		min-height: 2.25rem;
		cursor: pointer;
		transition: background-color var(--dur-1) var(--ease-out);
	}
	.ranges button:hover {
		color: var(--ink);
	}
	.ranges button[aria-pressed='true'] {
		color: var(--ink);
		background: var(--raised);
		box-shadow: inset 0 0 0 1px var(--border);
	}
	.notice {
		padding-left: var(--space-4);
		border-left: 2px solid var(--accent);
	}
	.sections[aria-busy='true'] {
		opacity: 0.6;
		transition: opacity var(--dur-2) var(--ease-out);
	}
	section {
		padding-top: var(--space-6);
		margin-top: var(--space-7);
		border-top: 1px solid var(--line);
	}
	section:first-child {
		margin-top: 0;
	}
	h2 {
		margin: 0 0 var(--space-5);
		font: 400 var(--step-3) / var(--leading-tight) var(--face-display);
	}
	h3 {
		margin: 0 0 var(--space-3);
		font: 600 var(--step--1) / 1.4 var(--face-serif);
		color: var(--ink);
	}
	h3.sub {
		margin-top: var(--space-6);
	}
	.teach {
		max-width: var(--measure);
		margin: 0 0 var(--space-4);
		color: var(--ink-2);
	}
	.caption {
		max-width: var(--measure);
		margin: var(--space-2) 0 var(--space-4);
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	.also {
		margin-top: var(--space-5);
	}
	.numbers {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-4) var(--space-7);
		margin: 0;
	}
	.numbers dt {
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	/* Headline figures: Young Serif keeps tabular, lining figures. */
	.numbers dd {
		margin: 0;
		font: 400 var(--step-3) / var(--leading-tight) var(--face-display);
		font-variant-numeric: tabular-nums lining-nums;
	}
	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(min(100%, 17rem), 1fr));
		gap: var(--space-6) var(--space-6);
	}
	.multiple {
		margin: 0;
		min-width: 0;
	}
	.multiple figcaption {
		margin-bottom: var(--space-2);
	}
	.multiple h3 {
		margin: 0;
	}
	.figure {
		margin: var(--space-1) 0 0;
		font: 400 var(--step-1) / var(--leading-tight) var(--face-display);
		font-variant-numeric: tabular-nums lining-nums;
	}
	.unit {
		margin: 0;
		font-size: var(--step--2);
		color: var(--ink-2);
	}
	.note {
		margin: var(--space-2) 0 0;
		font-size: var(--step--1);
		color: var(--ink);
	}
	.key {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-1) var(--space-4);
		margin: var(--space-2) 0 0;
		font-size: var(--step--2);
		color: var(--ink-2);
	}
	.swatch {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
	}
	.swatch svg,
	.kind svg {
		width: 1.5rem;
		height: 0.4rem;
		overflow: visible;
	}
	.swatch line {
		stroke: var(--ink);
		stroke-width: 1.5;
	}
	.swatch.dashed line {
		stroke-dasharray: 5 3;
	}
	.kind line {
		stroke-width: 1.5;
		stroke-linecap: round;
	}
	.term-head {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: var(--space-1) var(--space-3);
	}
	.term-head h3 {
		font: 400 var(--step-1) / var(--leading-tight) var(--face-serif);
	}
	.kind {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		font-size: var(--step--2);
		color: var(--ink-2);
	}
	.count {
		margin-left: auto;
		font-size: var(--step--2);
		color: var(--ink-2);
		font-variant-numeric: tabular-nums lining-nums;
	}
	.pair {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr));
		gap: var(--space-6);
		margin-top: var(--space-6);
	}
	.three {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr));
		gap: var(--space-6);
	}
	ul {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.terms li,
	.lines li {
		padding: var(--space-2) 0;
		border-bottom: 1px solid var(--line);
	}
	.terms li {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		justify-content: space-between;
		gap: 0 var(--space-3);
	}
	.lines {
		max-width: var(--measure);
		margin: 0;
	}
	.word {
		font-weight: 600;
	}
	.detail {
		margin: 0;
		font-size: var(--step--1);
		color: var(--ink-2);
	}
	.words {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2) var(--space-4);
	}
	.words li {
		display: inline-flex;
		align-items: baseline;
		gap: var(--space-2);
	}
	.words time,
	.focus time {
		font-size: var(--step--2);
		color: var(--ink-2);
		font-variant-numeric: tabular-nums lining-nums;
		white-space: nowrap;
	}
	a {
		color: var(--ink);
		text-decoration: underline;
		text-decoration-color: var(--border);
		text-underline-offset: 0.25em;
		transition: text-decoration-color var(--dur-1) var(--ease-out);
	}
	a:hover {
		text-decoration-color: var(--ink);
	}
	.focus {
		max-width: 48rem;
		margin-top: var(--space-4);
		margin-bottom: var(--space-4);
	}
	.focus li {
		display: grid;
		grid-template-columns: 4rem minmax(0, 1fr) auto;
		align-items: baseline;
		gap: var(--space-2) var(--space-4);
		padding: var(--space-3) 0;
		border-bottom: 1px solid var(--line);
	}
	.focus .title {
		margin: 0;
		font-weight: 600;
	}
	.focus .title a {
		text-decoration-color: transparent;
	}
	.focus .title a:hover {
		text-decoration-color: var(--border);
	}
	@media (max-width: 520px) {
		.focus li {
			grid-template-columns: minmax(0, 1fr) auto;
		}
		.focus time {
			grid-column: 1 / -1;
		}
	}
</style>
