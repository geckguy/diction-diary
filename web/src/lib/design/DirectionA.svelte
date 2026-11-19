<script lang="ts">
	// Direction A: the speaker's journal (spec §8). A typeset notebook page with
	// a margin column: the topic is the day's entry, notes live in the margin.
	import './kinds.css';
	import DesignBar from './DesignBar.svelte';
	import { typeSystems } from './typeA.ts';
	import { darkPalettes } from './darkA.ts';
	import { FakeMic, MAX_S, MARKS_S, TARGET_S, polar } from './fakeMic.svelte.ts';
	import {
		focus,
		kindInfo,
		mmss,
		review,
		rubricLabels,
		segments,
		streak,
		today,
		topic,
		usedKinds,
		type Rubric
	} from './fixtures.ts';

	let {
		variant = 'a',
		dark
	}: { variant?: keyof typeof typeSystems; dark?: keyof typeof darkPalettes } = $props();
	const type = $derived(typeSystems[variant]);
	const palette = $derived(dark ? darkPalettes[dark] : null);
	const typeStyle = $derived(
		[
			...Object.entries(type.vars),
			...Object.entries(palette?.tokens ?? {}).map(([k, v]) => [`--dark-${k}`, v])
		]
			.map(([k, v]) => `${k}: ${v}`)
			.join('; ')
	);
	const barName = $derived(palette ? `${type.name}, dark: ${palette.name}` : type.name);

	const mic = new FakeMic();
	$effect(() => {
		mic.start();
		return () => mic.stop();
	});

	const segs = segments();
	const coachNote = segs.find((s) => s.finding?.note)?.finding?.note;
	const R = 140;
	const C = 2 * Math.PI * R;
	const frac = $derived(mic.elapsed / MAX_S);
	const ring = $derived(66 + mic.level * 40);
	const rubric = Object.entries(review.rubric) as [keyof Rubric, number][];
</script>

<svelte:head>
	<link rel="preconnect" href="https://fonts.googleapis.com" />
	<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin="anonymous" />
	<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{type.fonts}&display=swap" />
</svelte:head>

<div class="dd-root a" style={typeStyle}>
	<DesignBar current={dark ? `${variant}-${dark}` : variant} name={barName} />

	<div class="book">
		<!-- Today -->
		<section class="screen" aria-labelledby="a-today">
			<h2 id="a-today" class="screen-name">Today</h2>
			<div class="spread">
				<div class="main">
					<p class="dateline">
						<time datetime="2026-11-17">{today.date}</time>
						<span class="num">Entry {today.dayNumber}</span>
					</p>
					<h1 class="topic">{topic.prompt}</h1>
					<p class="meta">An opinion, on philosophy</p>
					<div class="actions">
						<button type="button" class="start"><span class="dot"></span>Start recording</button>
						<button type="button" class="quiet">Skip this topic</button>
						<span class="hint"><kbd>Space</kbd> starts</span>
					</div>
				</div>
				<aside class="margin" aria-label="Margin notes">
					<div class="note">
						<p class="note-lead">Yesterday’s focus</p>
						<p class="note-title">{focus.title}</p>
						<p class="note-body">{focus.instruction}</p>
					</div>
					<div class="streak">
						<p>
							<span class="num big">{streak.current}</span> days running
							<span class="best">best <span class="num">{streak.best}</span></span>
						</p>
						<ol
							class="tally"
							aria-label="Last 28 days: {streak.days.filter(Boolean).length} spoken"
						>
							{#each streak.days as d, i (i)}
								<li class:on={d}><span class="dd-sr">{d ? 'spoken' : 'missed'}</span></li>
							{/each}
						</ol>
					</div>
				</aside>
			</div>
		</section>

		<!-- Record -->
		<section class="screen record" aria-labelledby="a-record">
			<h2 id="a-record" class="screen-name">Record</h2>
			<div class="stage">
				<p class="stage-topic">{topic.prompt}</p>
				<div class="dial" class:reduced={mic.reduced}>
					<svg
						viewBox="0 0 360 360"
						role="progressbar"
						aria-label="Recording time"
						aria-valuemin={0}
						aria-valuemax={MAX_S}
						aria-valuenow={Math.floor(mic.elapsed)}
						aria-valuetext="{mmss(mic.elapsed)} of a {mmss(TARGET_S)} target"
					>
						<!-- LevelRing: breathes with the voice -->
						<g aria-hidden="true">
							<circle class="echo" cx="180" cy="180" r={ring + 14} />
							<circle class="level" cx="180" cy="180" r={ring} />
						</g>
						<!-- TimerArc -->
						<circle class="track" cx="180" cy="180" r={R} />
						<circle
							class="progress"
							cx="180"
							cy="180"
							r={R}
							stroke-dasharray="{C * frac} {C}"
							transform="rotate(-90 180 180)"
						/>
						{#each MARKS_S as m (m)}
							{@const a = polar(180, 180, R - 9, m / MAX_S)}
							{@const b = polar(180, 180, R + 9, m / MAX_S)}
							{@const t = polar(180, 180, R + 24, m / MAX_S)}
							<line class="mark" x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
							<text class="mark-label" x={t.x} y={t.y}>{mmss(m)}</text>
						{/each}
					</svg>
					<p class="clock">
						<span class="num">{mmss(mic.elapsed)}</span>
						<span class="of">aim for {mmss(TARGET_S)}</span>
					</p>
				</div>
				<p class="live"><span class="rec"></span>Recording</p>
				<div class="actions centre">
					<button type="button" class="start">Stop and submit</button>
					<button type="button" class="quiet">Redo <kbd>R</kbd></button>
				</div>
			</div>
		</section>

		<!-- Feedback -->
		<section class="screen" aria-labelledby="a-feedback">
			<h2 id="a-feedback" class="screen-name">Feedback</h2>
			<div class="spread">
				<div class="main">
					<p class="gist">{review.gist}</p>

					<h3>What to change</h3>
					<ol class="issues">
						{#each review.issues as issue (issue.title)}
							<li>
								<p class="issue-title">{issue.title}</p>
								<p class="said"><span class="dd-sr">You said: </span>“{issue.quote}”</p>
								<p class="better">
									<span class="arrow" aria-hidden="true">→</span><span class="dd-sr"
										>Better:
									</span>{issue.better_version}
								</p>
								<p class="why">{issue.why}</p>
							</li>
						{/each}
					</ol>

					<h3>Your words</h3>
					<p class="transcript">
						{#each segs as s, i (i)}{#if s.finding}<span
									class="dd-k dd-k-{s.finding.kind}"
									data-kind={s.finding.kind}
									title={kindInfo[s.finding.kind].label}>{s.text}</span
								>{#if s.finding.note}<sup class="ref" aria-label="coach note">†</sup
									>{/if}{:else}{s.text}{/if}{/each}
					</p>
				</div>
				<aside class="margin" aria-label="Margin notes">
					<div class="note">
						<p class="note-lead">How the marks read</p>
						<ul class="legend">
							{#each usedKinds as k (k)}
								<li>
									<span class="dd-k dd-k-{k}">{kindInfo[k].label}</span>
									<span class="legend-meta">{kindInfo[k].line}, {kindInfo[k].meaning}</span>
								</li>
							{/each}
						</ul>
					</div>
					{#if coachNote}
						<div class="note">
							<p class="note-lead">† From your coach</p>
							<p class="note-body">{coachNote}</p>
						</div>
					{/if}
					<div class="note">
						<p class="note-lead">Tomorrow’s focus</p>
						<p class="note-title">{review.focus_next.title}</p>
						<p class="note-body">{review.focus_next.instruction}</p>
					</div>
					<dl class="rubric">
						{#each rubric as [k, v] (k)}
							<div>
								<dt>{rubricLabels[k]}</dt>
								<dd>
									<span class="pips" aria-hidden="true">
										{#each [1, 2, 3, 4, 5] as p (p)}<i class:on={p <= v}></i>{/each}
									</span>
									<span class="num">{v}/5</span>
								</dd>
							</div>
						{/each}
					</dl>
				</aside>
			</div>
		</section>
	</div>
</div>

<style>
	.a {
		/* Paper and ink by day. The dark value is a fallback that the dark
		   palette options (darkA.ts) replace through --dark-* variables. */
		--bg: light-dark(#f7f3ea, var(--dark-bg, #121826));
		--surface: light-dark(#fffdf8, var(--dark-surface, #1a2233));
		--raised: light-dark(#ffffff, var(--dark-raised, #222b3e));
		--line: light-dark(#dcd3c2, var(--dark-line, #2e384b));
		--border: light-dark(#c9bfab, var(--dark-border, #3d4860));
		--ink: light-dark(#1e1b16, var(--dark-ink, #ece6d9));
		--ink-2: light-dark(#5e574b, var(--dark-ink-2, #a9b1bf));
		--ink-3: light-dark(#6b6355, var(--dark-ink-3, #8b93a3));
		--accent: light-dark(#c0361a, var(--dark-accent, #ff7b5c));
		--accent-hover: light-dark(#a42d14, var(--dark-accent-hover, #ff977d));
		--on-accent: light-dark(#ffffff, var(--dark-on-accent, #1a0a05));
		--k-filler: light-dark(#9a6200, var(--dark-k-filler, #e2a94b));
		--k-hedge: light-dark(#3b5b8c, var(--dark-k-hedge, #93b3e3));
		--k-repetition: light-dark(#8a3a6d, var(--dark-k-repetition, #da8cc0));
		--k-restart: light-dark(#4c6a27, var(--dark-k-restart, #a8c77b));
		--k-overused: light-dark(#1c6c75, var(--dark-k-overused, #71c4cd));

		/* Faces and their tuning come from typeA.ts via the style attribute. */
		font: 400 var(--body-size)/1.55 var(--sans);
	}

	.book {
		max-width: 72rem;
		padding: 0 clamp(1rem, 5vw, 4rem) 6rem;
	}
	.screen {
		padding-top: clamp(2.5rem, 7vw, 5rem);
	}
	.screen-name {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		margin-bottom: 2rem;
		font: 600 0.875rem/1 var(--sans);
		color: var(--ink-2);
	}
	.screen-name::after {
		content: '';
		flex: 1;
		border-top: 1px solid var(--line);
	}

	.spread {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 16rem);
		gap: clamp(2rem, 5vw, 4.5rem);
	}
	.main {
		min-width: 0;
		max-width: 40rem;
	}
	.margin {
		min-width: 0;
		border-left: 1px solid var(--line);
		padding-left: 1.5rem;
		display: grid;
		align-content: start;
		gap: 2rem;
	}
	@media (max-width: 760px) {
		.spread {
			grid-template-columns: minmax(0, 1fr);
		}
		.margin {
			border-left: 0;
			padding-left: 0;
			border-top: 1px solid var(--line);
			padding-top: 1.5rem;
		}
	}

	.num {
		font-family: var(--mono);
		font-variant-numeric: tabular-nums lining-nums;
	}
	kbd {
		font: 500 0.75rem/1 var(--mono);
		border: 1px solid var(--line);
		border-bottom-width: 2px;
		border-radius: 4px;
		padding: 0.15rem 0.35rem;
		color: var(--ink);
	}

	/* Today */
	.dateline {
		display: flex;
		gap: 1rem;
		font-size: 0.9375rem;
		color: var(--ink-2);
	}
	.dateline .num {
		font-size: 0.8125rem;
		padding-top: 0.1rem;
	}
	.topic {
		margin: 1rem 0 1.25rem;
		font: var(--topic-wght) var(--topic-size) / var(--topic-lh) var(--display);
		letter-spacing: var(--topic-track);
		text-wrap: balance;
		hyphens: manual;
	}
	.meta {
		font-style: italic;
		color: var(--ink-2);
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.75rem 1.25rem;
		margin-top: 2.25rem;
	}
	.actions.centre {
		justify-content: center;
		margin-top: 1.5rem;
	}
	button {
		font: inherit;
		cursor: pointer;
	}
	button:focus-visible {
		outline: 2px solid var(--ink);
		outline-offset: 3px;
	}
	.start {
		display: inline-flex;
		align-items: center;
		gap: 0.6rem;
		background: var(--accent);
		color: var(--on-accent);
		border: 0;
		border-radius: 999px;
		padding: 0.75rem 1.4rem;
		font-weight: 600;
	}
	.start:hover {
		background: var(--accent-hover);
	}
	.dot {
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: currentColor;
	}
	.quiet {
		background: none;
		border: 0;
		color: var(--ink);
		text-decoration: underline;
		text-decoration-color: var(--line);
		text-underline-offset: 0.25em;
		padding: 0.5rem 0;
	}
	.hint {
		font-size: 0.875rem;
		color: var(--ink-2);
	}

	.note-lead {
		font-size: 0.875rem;
		font-style: italic;
		color: var(--ink-2);
		margin-bottom: 0.35rem;
	}
	.note-title {
		font: italic var(--note-wght) 1.375rem/1.2 var(--serif);
		margin-bottom: 0.4rem;
	}
	.note-body {
		font-size: 0.9375rem;
		color: var(--ink);
	}
	.streak p {
		color: var(--ink-2);
		font-size: 0.9375rem;
	}
	.big {
		font-size: 1.75rem;
		color: var(--ink);
		margin-right: 0.15rem;
	}
	.best {
		display: block;
		font-size: 0.875rem;
	}
	.tally {
		list-style: none;
		display: grid;
		grid-template-columns: repeat(14, 1fr);
		gap: 0.35rem 0.3rem;
		margin-top: 0.75rem;
		max-width: 13rem;
	}
	.tally li {
		height: 1rem;
		width: 3px;
		justify-self: center;
		border-radius: 2px;
		background: var(--line);
	}
	.tally li.on {
		background: var(--ink);
	}

	/* Record: everything but the dial falls away */
	.stage {
		display: grid;
		justify-items: center;
		text-align: center;
		padding: 1rem 0 2rem;
	}
	.stage-topic {
		max-width: 34rem;
		font: italic 400 1.125rem/1.4 var(--serif);
		color: var(--ink-2);
		margin-bottom: 1.5rem;
	}
	.dial {
		position: relative;
		width: min(100%, 22rem);
	}
	.dial svg {
		display: block;
		width: 100%;
		height: auto;
		overflow: visible;
	}
	.track {
		fill: none;
		stroke: var(--line);
		stroke-width: 2;
	}
	.progress {
		fill: none;
		stroke: var(--accent);
		stroke-width: 4;
		stroke-linecap: round;
	}
	.mark {
		stroke: var(--ink-2);
		stroke-width: 1.5;
	}
	.mark-label {
		font: 500 13px var(--mono);
		fill: var(--ink-2);
		text-anchor: middle;
		dominant-baseline: middle;
	}
	.level {
		fill: color-mix(in oklab, var(--accent) 14%, transparent);
		stroke: var(--accent);
		stroke-width: 1.5;
	}
	.echo {
		fill: none;
		stroke: color-mix(in oklab, var(--accent) 30%, transparent);
		stroke-width: 1;
	}
	.clock {
		position: absolute;
		inset: 0;
		display: grid;
		place-content: center;
		gap: 0.25rem;
	}
	.clock .num {
		font-size: clamp(2rem, 9vw, 2.75rem);
		font-weight: 500;
		line-height: 1;
	}
	.of {
		font-size: 0.875rem;
		color: var(--ink-2);
	}
	.live {
		display: inline-flex;
		align-items: center;
		gap: 0.5rem;
		margin-top: 0.75rem;
		color: var(--accent);
		font-weight: 600;
	}
	.rec {
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: var(--accent);
		animation: pulse 1.6s ease-in-out infinite;
	}
	@keyframes pulse {
		50% {
			opacity: 0.35;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.rec {
			animation: none;
		}
	}

	/* Feedback */
	.gist {
		font: italic 400 clamp(1.375rem, 3.4vw, 1.75rem) / 1.35 var(--serif);
		text-wrap: pretty;
		margin-bottom: 2.75rem;
	}
	h3 {
		font: 600 1rem/1.3 var(--sans);
		margin: 0 0 1.25rem;
	}
	.issues {
		list-style: none;
		display: grid;
		gap: 2rem;
		margin-bottom: 3rem;
	}
	.issue-title {
		font-weight: 600;
		margin-bottom: 0.5rem;
	}
	.said {
		font: italic 400 1.125rem/1.55 var(--serif);
		color: var(--ink-2);
	}
	.better {
		display: flex;
		gap: 0.6rem;
		font: 400 1.1875rem/1.5 var(--serif);
		margin: 0.35rem 0 0.5rem;
	}
	.arrow {
		color: var(--accent);
		font-family: var(--sans);
	}
	.why {
		font-size: 0.9375rem;
		color: var(--ink-2);
	}
	.transcript {
		font: 400 var(--text-size) / var(--text-lh) var(--serif);
		text-wrap: pretty;
	}
	.ref {
		color: var(--k-overused);
		font-family: var(--sans);
		font-weight: 700;
		margin-left: 0.1em;
	}
	.legend {
		list-style: none;
		display: grid;
		gap: 0.6rem;
	}
	.legend li {
		display: grid;
	}
	.legend .dd-k {
		font: 400 1.0625rem/1.5 var(--serif);
		justify-self: start;
	}
	.legend-meta {
		font-size: 0.875rem;
		color: var(--ink-2);
	}
	.rubric {
		display: grid;
		gap: 0.4rem;
		font-size: 0.9375rem;
	}
	.rubric div {
		display: flex;
		justify-content: space-between;
		gap: 1rem;
	}
	.rubric dd {
		display: flex;
		align-items: center;
		gap: 0.6rem;
		color: var(--ink-2);
		font-size: 0.8125rem;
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
</style>
