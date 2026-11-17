<script lang="ts">
	// Direction C: the prompter. Built like a stage teleprompter: centred, huge
	// condensed type you can read from across the room, one thing at a time.
	// Lilac house lights, aubergine stage, a cobalt "on air" light.
	import './kinds.css';
	import DesignBar from './DesignBar.svelte';
	import { FakeMic, MAX_S, MARKS_S, TARGET_S, polar } from './fakeMic.svelte.ts';
	import {
		findings,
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

	const mic = new FakeMic();
	$effect(() => {
		mic.start();
		return () => mic.stop();
	});

	// A half-dial over the clock: nine o'clock is 0:00, three o'clock is 3:00.
	const at = (s: number) => -0.25 + 0.5 * (s / MAX_S);
	function arc(r: number, f0: number, f1: number) {
		const a = polar(200, 200, r, f0);
		const b = polar(200, 200, r, f1);
		return `M ${a.x} ${a.y} A ${r} ${r} 0 0 1 ${b.x} ${b.y}`;
	}
	const segs = segments();
	const rubric = Object.entries(review.rubric) as [keyof Rubric, number][];
	const recent = streak.days.slice(-14);
</script>

<svelte:head>
	<link rel="preconnect" href="https://fonts.googleapis.com" />
	<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin="anonymous" />
	<link
		rel="stylesheet"
		href="https://fonts.googleapis.com/css2?family=Big+Shoulders+Display:wght@500..900&family=Libre+Franklin:ital,wght@0,400..700;1,400..700&display=swap"
	/>
</svelte:head>

<div class="dd-root c">
	<DesignBar current="c" name="Direction C: the prompter" />

	<!-- Today -->
	<section class="screen" aria-labelledby="c-today">
		<h2 id="c-today" class="screen-name">Today</h2>
		<div class="col">
			<p class="streak">
				<span class="bars" aria-hidden="true">
					{#each recent as d, i (i)}<i class:on={d}></i>{/each}
				</span>
				<span>Day <span class="fig">{streak.current}</span> in a row, best {streak.best}</span>
			</p>
			<h1 class="topic">{topic.prompt}</h1>
			<p class="direction">
				<span class="from">From yesterday:</span>
				<strong>{focus.title}.</strong>
				{focus.instruction}
			</p>
			<div class="actions">
				<button type="button" class="go">Start</button>
				<button type="button" class="link">Skip this topic</button>
			</div>
			<p class="meta"><time datetime="2026-11-17">{today.date}</time>. Press Space to start.</p>
		</div>
	</section>

	<!-- Record -->
	<section class="screen stage" aria-labelledby="c-record">
		<h2 id="c-record" class="screen-name">Record</h2>
		<div class="col">
			<p class="stage-topic">{topic.prompt}</p>
			<div class="dial">
				<svg
					viewBox="0 0 400 290"
					role="progressbar"
					aria-label="Recording time"
					aria-valuemin={0}
					aria-valuemax={MAX_S}
					aria-valuenow={Math.floor(mic.elapsed)}
					aria-valuetext="{mmss(mic.elapsed)} of a {mmss(TARGET_S)} target"
				>
					<!-- LevelRing: three rings swell with the voice -->
					<g aria-hidden="true" class="rings">
						{#each [0.55, 0.8, 1] as k, i (i)}
							<circle
								cx="200"
								cy="200"
								r={44 + mic.level * 70 * k}
								style="opacity: {0.5 - i * 0.14}"
							/>
						{/each}
					</g>
					<!-- TimerArc -->
					<path class="track" d={arc(170, at(0), at(MAX_S))} />
					<path class="fill" d={arc(170, at(0), at(Math.max(0.5, mic.elapsed)))} />
					{#each MARKS_S as m (m)}
						{@const a = polar(200, 200, 156, at(m))}
						{@const b = polar(200, 200, 184, at(m))}
						{@const t = polar(200, 200, 140, at(m))}
						<line class="mark" x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
						<text class="mark-label" x={t.x} y={t.y}>{mmss(m)}</text>
					{/each}
					<text class="clock" x="200" y="236">{mmss(mic.elapsed)}</text>
				</svg>
			</div>
			<p class="on-air"><span class="lamp"></span>On air, aim for {mmss(TARGET_S)}</p>
			<div class="actions">
				<button type="button" class="go small">Done</button>
				<button type="button" class="link on-stage">Redo</button>
			</div>
		</div>
	</section>

	<!-- Feedback -->
	<section class="screen" aria-labelledby="c-feedback">
		<h2 id="c-feedback" class="screen-name">Feedback</h2>
		<div class="col">
			<p class="gist">{review.gist}</p>

			<ol class="issues">
				{#each review.issues as issue (issue.title)}
					<li>
						<p class="i-title">{issue.title}</p>
						<p class="said"><span class="dd-sr">You said: </span>“{issue.quote}”</p>
						<p class="turn" aria-hidden="true">becomes</p>
						<p class="better"><span class="dd-sr">Better: </span>{issue.better_version}</p>
						<p class="why">{issue.why}</p>
					</li>
				{/each}
			</ol>
		</div>

		<div class="prompter">
			<ul class="legend" aria-label="Marks">
				{#each usedKinds as k (k)}
					<li><span class="dd-k dd-k-{k} hl t-{k}">{kindInfo[k].label}</span></li>
				{/each}
			</ul>
			<p class="transcript">
				{#each segs as s, i (i)}{#if s.finding}<span
							class="dd-k dd-k-{s.finding.kind} hl t-{s.finding.kind}"
							data-kind={s.finding.kind}
							title={kindInfo[s.finding.kind].label}>{s.text}</span
						>{:else}{s.text}{/if}{/each}
			</p>
			{#each findings.filter((f) => f.note) as f (f.id)}
				<p class="coach"><span class="dd-k dd-k-{f.kind} hl t-{f.kind}">{f.term}</span> {f.note}</p>
			{/each}
		</div>

		<div class="col">
			<dl class="rubric">
				{#each rubric as [k, v] (k)}
					<div>
						<dt>{rubricLabels[k]}</dt>
						<dd class="fig">{v}</dd>
					</div>
				{/each}
			</dl>
			<p class="next">
				<strong>Next time: {review.focus_next.title}.</strong>
				{review.focus_next.instruction}
			</p>
		</div>
	</section>
</div>

<style>
	.c {
		--bg: light-dark(#f4f1fa, #15111e);
		--ink: light-dark(#1d1630, #f1ecfa);
		--ink-2: light-dark(#544a6b, #b3a9c7);
		--line: light-dark(#d9d2e8, #342c45);
		--accent: light-dark(#2b45d9, #8ea0ff);
		--on-accent: light-dark(#ffffff, #0c1240);
		--stage: light-dark(#1d1630, #0b0912);
		--on-stage: light-dark(#f1ecfa, #f1ecfa);
		--on-stage-2: light-dark(#b3a9c7, #a99fbd);
		--stage-accent: light-dark(#8ea0ff, #8ea0ff);
		--on-stage-accent: light-dark(#0c1240, #0c1240);
		--k-filler: light-dark(#c2410c, #fb923c);
		--k-hedge: light-dark(#0369a1, #7dd3fc);
		--k-repetition: light-dark(#a21caf, #f0abfc);
		--k-restart: light-dark(#4d7c0f, #bef264);
		--k-overused: light-dark(#b45309, #fcd34d);
		--t-filler: light-dark(#fde4d6, #3a2318);
		--t-hedge: light-dark(#dceefa, #142f45);
		--t-repetition: light-dark(#f7def9, #3a1b41);
		--t-restart: light-dark(#e4f1d2, #243419);
		--t-overused: light-dark(#fbebcf, #3a2e12);

		--display: 'Big Shoulders Display', 'Bebas Neue', 'Oswald', Impact, 'Arial Narrow', sans-serif;
		--sans: 'Libre Franklin', 'Franklin Gothic Book', 'Helvetica Neue', Arial, sans-serif;

		font: 400 1.0625rem/1.6 var(--sans);
		text-align: center;
	}

	.screen {
		padding: clamp(2.5rem, 8vw, 6rem) 1rem;
	}
	.screen-name {
		font: 700 1rem/1 var(--display);
		letter-spacing: 0.04em;
		color: var(--ink-2);
		margin-bottom: 2.5rem;
	}
	.col {
		max-width: 60rem;
		margin: 0 auto;
	}
	.fig {
		font-family: var(--display);
		font-variant-numeric: tabular-nums;
	}

	/* Today */
	.streak {
		display: inline-flex;
		flex-wrap: wrap;
		justify-content: center;
		align-items: center;
		gap: 0.75rem;
		color: var(--ink-2);
		font-size: 0.9375rem;
	}
	.streak .fig {
		font-size: 1.375rem;
		font-weight: 700;
		color: var(--ink);
	}
	.bars {
		display: inline-flex;
		gap: 3px;
		align-items: end;
		height: 1.25rem;
	}
	.bars i {
		width: 4px;
		height: 40%;
		background: var(--line);
		border-radius: 1px;
	}
	.bars i.on {
		height: 100%;
		background: var(--ink);
	}
	.topic {
		font: 800 clamp(2.75rem, 10vw, 7.25rem) / 0.92 var(--display);
		letter-spacing: -0.005em;
		margin: 1.75rem auto 2rem;
		max-width: 16ch;
		text-wrap: balance;
	}
	.direction {
		max-width: 34rem;
		margin: 0 auto;
		font-style: italic;
		color: var(--ink-2);
	}
	.direction strong {
		font-style: normal;
		color: var(--ink);
	}
	.from {
		display: block;
		font-style: normal;
		font-size: 0.875rem;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		align-items: center;
		gap: 1.25rem 2rem;
		margin-top: 2.5rem;
	}
	button {
		font: inherit;
		cursor: pointer;
	}
	button:focus-visible {
		outline: 3px solid var(--accent);
		outline-offset: 4px;
	}
	.go {
		width: 7rem;
		height: 7rem;
		border-radius: 50%;
		border: 0;
		background: var(--accent);
		color: var(--on-accent);
		font: 800 1.75rem/1 var(--display);
		letter-spacing: 0.02em;
	}
	.go.small {
		width: 5.5rem;
		height: 5.5rem;
		font-size: 1.375rem;
		background: var(--stage-accent);
		color: var(--on-stage-accent);
	}
	.link {
		background: none;
		border: 0;
		color: var(--ink);
		text-decoration: underline;
		text-underline-offset: 0.25em;
		padding: 0.5rem;
	}
	.link.on-stage {
		color: var(--on-stage);
	}
	.meta {
		margin-top: 2rem;
		font-size: 0.875rem;
		color: var(--ink-2);
	}

	/* Record: the house lights go down */
	.stage {
		background: var(--stage);
		color: var(--on-stage);
	}
	.stage .screen-name {
		color: var(--on-stage-2);
	}
	.stage-topic {
		font: 600 clamp(1.125rem, 2.6vw, 1.5rem) / 1.2 var(--display);
		color: var(--on-stage-2);
		max-width: 36rem;
		margin: 0 auto 1rem;
	}
	.dial {
		width: min(100%, 30rem);
		margin: 0 auto;
	}
	.dial svg {
		display: block;
		width: 100%;
		height: auto;
		overflow: visible;
	}
	.rings circle {
		fill: color-mix(in oklab, var(--stage-accent) 22%, transparent);
	}
	.track,
	.fill {
		fill: none;
		stroke-linecap: round;
	}
	.track {
		stroke: color-mix(in oklab, var(--on-stage-2) 30%, transparent);
		stroke-width: 6;
	}
	.fill {
		stroke: var(--stage-accent);
		stroke-width: 6;
	}
	.mark {
		stroke: var(--on-stage);
		stroke-width: 2.5;
	}
	.mark-label {
		font: 700 18px var(--display);
		fill: var(--on-stage-2);
		text-anchor: middle;
		dominant-baseline: middle;
	}
	.clock {
		font: 800 108px var(--display);
		fill: var(--on-stage);
		text-anchor: middle;
		font-variant-numeric: tabular-nums;
	}
	.on-air {
		display: inline-flex;
		align-items: center;
		gap: 0.6rem;
		font-weight: 600;
		color: var(--stage-accent);
	}
	.lamp {
		width: 0.75rem;
		height: 0.75rem;
		border-radius: 50%;
		background: var(--stage-accent);
		animation: glow 2s ease-in-out infinite;
	}
	@keyframes glow {
		50% {
			box-shadow: 0 0 0 6px color-mix(in oklab, var(--stage-accent) 25%, transparent);
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.lamp {
			animation: none;
		}
	}

	/* Feedback */
	.gist {
		font: 700 clamp(1.75rem, 4.6vw, 3rem) / 1.08 var(--display);
		max-width: 24ch;
		margin: 0 auto 4rem;
		text-wrap: balance;
	}
	.issues {
		list-style: none;
		display: grid;
		gap: 3.5rem;
		max-width: 40rem;
		margin: 0 auto;
	}
	.i-title {
		font-weight: 700;
		font-size: 0.9375rem;
		margin-bottom: 0.75rem;
	}
	.said {
		font-style: italic;
		color: var(--ink-2);
	}
	.turn {
		font-size: 0.875rem;
		color: var(--ink-2);
		margin: 0.4rem 0;
	}
	.better {
		font: 700 clamp(1.5rem, 4vw, 2.25rem) / 1.1 var(--display);
		text-wrap: balance;
	}
	.why {
		margin: 0.75rem auto 0;
		max-width: 30rem;
		font-size: 0.9375rem;
		color: var(--ink-2);
	}

	.prompter {
		max-width: 40rem;
		margin: 5rem auto 4rem;
		text-align: left;
	}
	.legend {
		list-style: none;
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		gap: 0.5rem 0.75rem;
		margin-bottom: 2rem;
		font-size: 0.9375rem;
	}
	.hl {
		border-radius: 3px;
		padding: 0.05em 0.15em;
		box-decoration-break: clone;
		-webkit-box-decoration-break: clone;
		background: var(--t);
	}
	.t-filler {
		--t: var(--t-filler);
	}
	.t-hedge {
		--t: var(--t-hedge);
	}
	.t-repetition {
		--t: var(--t-repetition);
	}
	.t-restart {
		--t: var(--t-restart);
	}
	.t-overused {
		--t: var(--t-overused);
	}
	.transcript {
		font-size: clamp(1.25rem, 3vw, 1.625rem);
		line-height: 1.8;
	}
	.coach {
		margin-top: 1.5rem;
		padding-top: 1.25rem;
		border-top: 1px solid var(--line);
		color: var(--ink-2);
	}
	.coach .hl {
		color: var(--ink);
		margin-right: 0.35rem;
	}

	.rubric {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		gap: 1.5rem clamp(1.25rem, 4vw, 3rem);
	}
	.rubric div {
		display: flex;
		flex-direction: column-reverse;
	}
	.rubric dd {
		font-size: clamp(2.75rem, 8vw, 4rem);
		font-weight: 800;
		line-height: 1;
	}
	.rubric dt {
		font-size: 0.875rem;
		color: var(--ink-2);
	}
	.next {
		max-width: 34rem;
		margin: 3rem auto 0;
	}
</style>
