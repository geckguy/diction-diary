<script lang="ts">
	// Direction B: the rehearsal score. Speech laid out like a conductor's score:
	// a left rail names each system, the take is plotted against time, and the
	// record view is an instrument panel. Cool paper, indigo ink, a magenta cue.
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
		words,
		type Rubric
	} from './fixtures.ts';

	const mic = new FakeMic();
	$effect(() => {
		mic.start();
		return () => mic.stop();
	});

	// The gauge sweeps 270°, from seven-thirty to four-thirty.
	const SWEEP = 0.75;
	const START = -0.375;
	const at = (s: number) => START + SWEEP * (s / MAX_S);
	function arc(r: number, f0: number, f1: number) {
		const a = polar(160, 160, r, f0);
		const b = polar(160, 160, r, f1);
		const large = f1 - f0 > 0.5 ? 1 : 0;
		return `M ${a.x} ${a.y} A ${r} ${r} 0 ${large} 1 ${b.x} ${b.y}`;
	}
	const TICKS = 40;
	const lit = $derived(Math.round(mic.level * TICKS));

	const segs = segments();
	const duration = words[words.length - 1].end;
	const lanes = usedKinds.map((k) => ({
		kind: k,
		marks: findings
			.filter((f) => f.kind === k)
			.map((f) => ({
				x: (words[f.start_idx].start / duration) * 100,
				w: Math.max(0.8, ((words[f.end_idx].end - words[f.start_idx].start) / duration) * 100),
				term: f.term,
				note: f.note
			}))
	}));
	const rubric = Object.entries(review.rubric) as [keyof Rubric, number][];
	const weeks = [0, 1, 2, 3].map((w) => streak.days.slice(w * 7, w * 7 + 7));
</script>

<svelte:head>
	<link rel="preconnect" href="https://fonts.googleapis.com" />
	<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin="anonymous" />
	<link
		rel="stylesheet"
		href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wdth,wght@12..96,75..100,400..800&family=Atkinson+Hyperlegible+Next:ital,wght@0,400..700;1,400..700&family=Atkinson+Hyperlegible+Mono:wght@400..600&display=swap"
	/>
</svelte:head>

<div class="dd-root b">
	<DesignBar current="b" name="Direction B: the rehearsal score" />

	<div class="score">
		<!-- Today -->
		<section class="screen" aria-labelledby="b-today">
			<h2 id="b-today" class="screen-name">Today</h2>
			<div class="sys">
				<aside class="rail" aria-label="Focus">
					<p class="rail-label">Carry over</p>
					<div class="cue-note">
						<p class="cue-title">{focus.title}</p>
						<p class="cue-body">{focus.instruction}</p>
					</div>
				</aside>
				<div class="body">
					<p class="kicker">
						<time datetime="2026-11-17">{today.date}</time>, opinion, philosophy
					</p>
					<h1 class="topic">{topic.prompt}</h1>
					<div class="today-foot">
						<div class="actions">
							<button type="button" class="primary">
								<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="5" /></svg>
								Start recording
							</button>
							<button type="button" class="secondary">Skip topic</button>
						</div>
						<figure class="streak">
							<div class="weeks" aria-hidden="true">
								{#each weeks as wk, wi (wi)}
									<div class="week">
										{#each wk as d, di (di)}<i class:on={d}></i>{/each}
									</div>
								{/each}
							</div>
							<figcaption>
								<span class="mono strong">{streak.current}</span> days in a row
								<span class="sub"
									>Best run <span class="mono">{streak.best}</span>. Last 4 weeks shown.</span
								>
							</figcaption>
						</figure>
					</div>
				</div>
			</div>
		</section>

		<!-- Record -->
		<section class="screen" aria-labelledby="b-record">
			<h2 id="b-record" class="screen-name">Record</h2>
			<div class="stage">
				<div class="instrument">
					<svg
						class="gauge"
						viewBox="0 0 320 300"
						role="progressbar"
						aria-label="Recording time"
						aria-valuemin={0}
						aria-valuemax={MAX_S}
						aria-valuenow={Math.floor(mic.elapsed)}
						aria-valuetext="{mmss(mic.elapsed)} of a {mmss(TARGET_S)} target"
					>
						<!-- TimerArc: the band between 1:00 and 2:00 is the sweet spot -->
						<path class="g-track" d={arc(130, at(0), at(MAX_S))} />
						<path class="g-zone" d={arc(130, at(60), at(TARGET_S))} />
						<path class="g-fill" d={arc(130, at(0), at(Math.max(0.5, mic.elapsed)))} />
						{#each MARKS_S as m (m)}
							{@const p = polar(160, 160, 150, at(m))}
							{@const a = polar(160, 160, 118, at(m))}
							{@const b = polar(160, 160, 142, at(m))}
							<line class="g-mark" x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
							<text class="g-label" x={p.x} y={p.y}>{mmss(m)}</text>
						{/each}
						<!-- LevelRing: ticks light up with the voice -->
						<g aria-hidden="true">
							{#each Array.from({ length: TICKS }, (_, i) => i) as i (i)}
								{@const a = polar(160, 160, 78, i / TICKS)}
								{@const b = polar(160, 160, 96, i / TICKS)}
								<line class="tick" class:lit={i < lit} x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
							{/each}
						</g>
						<text class="g-time" x="160" y="168">{mmss(mic.elapsed)}</text>
					</svg>
					<div class="readout">
						<p class="on-air"><span class="lamp"></span>Mic live</p>
						<dl>
							<div>
								<dt>Elapsed</dt>
								<dd class="mono">{mmss(mic.elapsed)}</dd>
							</div>
							<div>
								<dt>Target</dt>
								<dd class="mono">{mmss(TARGET_S)}</dd>
							</div>
							<div>
								<dt>Stops at</dt>
								<dd class="mono">{mmss(MAX_S)}</dd>
							</div>
						</dl>
						<div class="actions">
							<button type="button" class="primary on-stage">Stop and submit</button>
							<button type="button" class="ghost">Redo</button>
						</div>
						<p class="keys"><kbd>Space</kbd> stop <kbd>R</kbd> redo</p>
					</div>
				</div>
			</div>
		</section>

		<!-- Feedback -->
		<section class="screen" aria-labelledby="b-feedback">
			<h2 id="b-feedback" class="screen-name">Feedback</h2>

			<div class="sys">
				<p class="rail rail-label">In short</p>
				<div class="body"><p class="gist">{review.gist}</p></div>
			</div>

			<div class="sys">
				<p class="rail rail-label">Changes</p>
				<div class="body">
					<table class="issues">
						<thead>
							<tr><th scope="col">You said</th><th scope="col">Try instead</th></tr>
						</thead>
						<tbody>
							{#each review.issues as issue (issue.title)}
								<tr>
									<td class="said">
										<p class="i-title">{issue.title}</p>
										<p>“{issue.quote}”</p>
									</td>
									<td class="better">
										<p>{issue.better_version}</p>
										<p class="why">{issue.why}</p>
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</div>
			</div>

			<div class="sys">
				<p class="rail rail-label">Across the take</p>
				<div class="body">
					<div
						class="lanes"
						role="img"
						aria-label="Where each kind of finding falls in the recording"
					>
						{#each lanes as lane (lane.kind)}
							<div class="lane">
								<span class="lane-name dd-k dd-k-{lane.kind}">{kindInfo[lane.kind].label}</span>
								<span class="lane-track">
									{#each lane.marks as m, i (i)}
										<i class="lane-mark k-{lane.kind}" style="left: {m.x}%; width: {m.w}%"></i>
									{/each}
								</span>
							</div>
						{/each}
						<div class="lane axis" aria-hidden="true">
							<span></span>
							<span class="lane-track">
								<span class="mono">0:00</span><span class="mono">{mmss(duration)}</span>
							</span>
						</div>
					</div>
				</div>
			</div>

			<div class="sys">
				<div class="rail">
					<p class="rail-label">Transcript</p>
					<ul class="legend">
						{#each usedKinds as k (k)}
							<li>
								<span class="dd-k dd-k-{k}">{kindInfo[k].line}</span>
								{kindInfo[k].label.toLowerCase()}
							</li>
						{/each}
					</ul>
				</div>
				<div class="body">
					<div class="sheet">
						<p class="transcript">
							{#each segs as s, i (i)}{#if s.finding}<span
										class="dd-k dd-k-{s.finding.kind}"
										data-kind={s.finding.kind}
										title={kindInfo[s.finding.kind].label}>{s.text}</span
									>{#if s.finding.note}<sup class="ref">coach</sup>{/if}{:else}{s.text}{/if}{/each}
						</p>
						{#each findings.filter((f) => f.note) as f (f.id)}
							<p class="coach-note">
								<span class="ref">coach</span> <span class="dd-k dd-k-{f.kind}">{f.term}</span>: {f.note}
							</p>
						{/each}
					</div>
				</div>
			</div>

			<div class="sys">
				<p class="rail rail-label">Scores</p>
				<div class="body">
					<dl class="rubric">
						{#each rubric as [k, v] (k)}
							<div>
								<dt>{rubricLabels[k]}</dt>
								<dd>
									<span class="bar" aria-hidden="true"
										>{#each [1, 2, 3, 4, 5] as p (p)}<i class:on={p <= v}></i>{/each}</span
									>
									<span class="mono">{v} of 5</span>
								</dd>
							</div>
						{/each}
					</dl>
					<p class="next"><strong>Next time:</strong> {review.focus_next.instruction}</p>
				</div>
			</div>
		</section>
	</div>
</div>

<style>
	.b {
		--bg: light-dark(#edf0f3, #0f151c);
		--surface: light-dark(#ffffff, #18212b);
		--ink: light-dark(#15202e, #e6ebf0);
		--ink-2: light-dark(#4a5667, #9daab8);
		--line: light-dark(#cbd3dc, #2a3644);
		--accent: light-dark(#b0175b, #ff74ac);
		--on-accent: light-dark(#ffffff, #24050f);
		--stage: light-dark(#15202e, #070b10);
		--on-stage: light-dark(#eef2f6, #e6ebf0);
		--on-stage-2: light-dark(#a9b6c4, #93a1b0);
		--stage-accent: light-dark(#ff74ac, #ff74ac);
		--on-stage-accent: light-dark(#1a0510, #1a0510);
		--k-filler: light-dark(#a35200, #f5a524);
		--k-hedge: light-dark(#4338ca, #a5b4fc);
		--k-repetition: light-dark(#0f766e, #5eead4);
		--k-restart: light-dark(#7e22ce, #d8b4fe);
		--k-overused: light-dark(#3f6212, #a3e635);

		--display: 'Bricolage Grotesque', 'Avenir Next Condensed', 'Arial Narrow', sans-serif;
		--sans:
			'Atkinson Hyperlegible Next', 'Atkinson Hyperlegible', 'Helvetica Neue', Arial, sans-serif;
		--mono: 'Atkinson Hyperlegible Mono', ui-monospace, 'SF Mono', Menlo, monospace;

		font: 400 1rem/1.55 var(--sans);
	}

	.score {
		max-width: 76rem;
		margin: 0 auto;
		padding: 0 clamp(1rem, 4vw, 3rem) 5rem;
	}
	.screen {
		padding-top: clamp(2rem, 6vw, 4rem);
	}
	.screen-name {
		font: 700 clamp(1.5rem, 3vw, 2rem) / 1 var(--display);
		font-variation-settings: 'wdth' 80;
		padding-bottom: 0.75rem;
		margin-bottom: 1.5rem;
		border-bottom: 2px solid var(--ink);
	}

	/* A score system: rail label on the left, music on the right */
	.sys {
		display: grid;
		grid-template-columns: minmax(0, 12rem) minmax(0, 1fr);
		gap: 0 2rem;
		padding: 1.25rem 0;
		border-bottom: 1px solid var(--line);
	}
	.sys:last-child {
		border-bottom: 0;
	}
	.rail,
	.body {
		min-width: 0;
	}
	.rail-label {
		font-weight: 700;
		font-size: 0.9375rem;
		margin-bottom: 0.5rem;
	}
	@media (max-width: 720px) {
		.sys {
			grid-template-columns: minmax(0, 1fr);
		}
	}
	.mono {
		font-family: var(--mono);
		font-variant-numeric: tabular-nums;
	}
	kbd {
		font: 500 0.75rem/1 var(--mono);
		border: 1px solid var(--on-stage-2);
		border-radius: 3px;
		padding: 0.15rem 0.35rem;
		margin-right: 0.15rem;
	}

	/* Today */
	.cue-note {
		border-left: 3px solid var(--k-hedge);
		padding: 0.25rem 0 0.25rem 0.85rem;
	}
	.cue-title {
		font-weight: 700;
		margin-bottom: 0.25rem;
	}
	.cue-body {
		font-size: 0.9375rem;
		color: var(--ink-2);
	}
	.kicker {
		color: var(--ink-2);
		font-size: 0.9375rem;
	}
	.topic {
		font: 650 clamp(2rem, 5.6vw, 4rem) / 1.02 var(--display);
		font-variation-settings: 'wdth' 82;
		letter-spacing: -0.01em;
		margin: 0.5rem 0 2rem;
		max-width: 22ch;
		text-wrap: balance;
	}
	.today-foot {
		display: flex;
		flex-wrap: wrap;
		justify-content: space-between;
		align-items: end;
		gap: 2rem;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: 0.75rem;
	}
	button {
		font: inherit;
		cursor: pointer;
		border-radius: 6px;
		padding: 0.7rem 1.1rem;
		font-weight: 700;
	}
	button:focus-visible {
		outline: 3px solid var(--k-hedge);
		outline-offset: 2px;
	}
	.primary {
		display: inline-flex;
		align-items: center;
		gap: 0.5rem;
		background: var(--accent);
		color: var(--on-accent);
		border: 0;
	}
	.primary svg {
		width: 1rem;
		fill: currentColor;
	}
	.secondary {
		background: var(--surface);
		color: var(--ink);
		border: 1px solid var(--line);
	}
	.streak {
		display: flex;
		gap: 1rem;
		align-items: center;
	}
	.weeks {
		display: grid;
		gap: 3px;
	}
	.week {
		display: grid;
		grid-template-columns: repeat(7, 12px);
		gap: 3px;
	}
	.week i {
		height: 12px;
		border-radius: 2px;
		background: var(--line);
	}
	.week i.on {
		background: var(--ink);
	}
	figcaption {
		font-size: 0.9375rem;
	}
	.strong {
		font-weight: 600;
		font-size: 1.25rem;
	}
	.sub {
		display: block;
		color: var(--ink-2);
		font-size: 0.875rem;
	}

	/* Record: an instrument panel; the rest of the page goes dark */
	.stage {
		background: var(--stage);
		color: var(--on-stage);
		border-radius: 10px;
		padding: clamp(1.25rem, 4vw, 3rem);
	}
	.instrument {
		display: grid;
		grid-template-columns: minmax(0, 22rem) minmax(0, 1fr);
		gap: clamp(1.5rem, 5vw, 4rem);
		align-items: center;
		max-width: 52rem;
		margin: 0 auto;
	}
	@media (max-width: 640px) {
		.instrument {
			grid-template-columns: minmax(0, 1fr);
		}
	}
	.gauge {
		width: 100%;
		height: auto;
		display: block;
		overflow: visible;
	}
	.g-track,
	.g-zone,
	.g-fill {
		fill: none;
		stroke-linecap: butt;
	}
	.g-track {
		stroke: color-mix(in oklab, var(--on-stage-2) 30%, transparent);
		stroke-width: 14;
	}
	.g-zone {
		stroke: color-mix(in oklab, var(--on-stage-2) 55%, transparent);
		stroke-width: 14;
	}
	.g-fill {
		stroke: var(--stage-accent);
		stroke-width: 6;
	}
	.g-mark {
		stroke: var(--on-stage);
		stroke-width: 2;
	}
	.g-label {
		font: 500 14px var(--mono);
		fill: var(--on-stage-2);
		text-anchor: middle;
		dominant-baseline: middle;
	}
	.g-time {
		font: 500 40px var(--mono);
		fill: var(--on-stage);
		text-anchor: middle;
	}
	.tick {
		stroke: color-mix(in oklab, var(--on-stage-2) 35%, transparent);
		stroke-width: 3;
		stroke-linecap: round;
	}
	.tick.lit {
		stroke: var(--stage-accent);
	}
	.on-air {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		font-weight: 700;
		color: var(--stage-accent);
		margin-bottom: 1.25rem;
	}
	.lamp {
		width: 0.7rem;
		height: 0.7rem;
		border-radius: 50%;
		background: var(--stage-accent);
		box-shadow: 0 0 0 4px color-mix(in oklab, var(--stage-accent) 25%, transparent);
	}
	.readout dl {
		display: grid;
		grid-template-columns: repeat(3, auto);
		justify-content: start;
		gap: 0 2rem;
		margin-bottom: 1.5rem;
	}
	.readout dt {
		font-size: 0.875rem;
		color: var(--on-stage-2);
	}
	.readout dd {
		font-size: 1.5rem;
	}
	.on-stage {
		background: var(--stage-accent);
		color: var(--on-stage-accent);
	}
	.ghost {
		background: none;
		color: var(--on-stage);
		border: 1px solid var(--on-stage-2);
	}
	.keys {
		margin-top: 1rem;
		font-size: 0.875rem;
		color: var(--on-stage-2);
	}

	/* Feedback */
	.gist {
		font: 600 clamp(1.25rem, 2.6vw, 1.625rem) / 1.3 var(--display);
		font-variation-settings: 'wdth' 90;
		max-width: 38em;
	}
	.issues {
		width: 100%;
		border-collapse: collapse;
		text-align: left;
	}
	.issues th {
		font-size: 0.875rem;
		font-weight: 700;
		color: var(--ink-2);
		padding: 0 1rem 0.5rem 0;
	}
	.issues td {
		vertical-align: top;
		padding: 0.9rem 1rem 0.9rem 0;
		border-top: 1px solid var(--line);
		width: 50%;
	}
	.i-title {
		font-weight: 700;
		margin-bottom: 0.25rem;
	}
	.said p:last-child {
		color: var(--ink-2);
		font-style: italic;
	}
	.better p:first-child {
		font-weight: 600;
		border-left: 3px solid var(--accent);
		padding-left: 0.75rem;
	}
	.why {
		margin-top: 0.4rem;
		font-size: 0.875rem;
		color: var(--ink-2);
		padding-left: calc(0.75rem + 3px);
	}
	@media (max-width: 640px) {
		.issues thead {
			display: none;
		}
		.issues tr,
		.issues td {
			display: block;
			width: auto;
		}
		.issues td.better {
			border-top: 0;
			padding-top: 0;
		}
	}

	.lanes {
		display: grid;
		gap: 0.6rem;
	}
	.lane {
		display: grid;
		grid-template-columns: 7rem minmax(0, 1fr);
		align-items: center;
		gap: 1rem;
	}
	.lane-name {
		font-size: 0.875rem;
		justify-self: start;
	}
	.lane-track {
		position: relative;
		height: 14px;
		border-bottom: 1px solid var(--line);
	}
	.lane-mark {
		position: absolute;
		top: 1px;
		height: 12px;
		min-width: 4px;
		border-radius: 2px;
		background: var(--k);
	}
	.k-filler {
		--k: var(--k-filler);
	}
	.k-hedge {
		--k: var(--k-hedge);
	}
	.k-repetition {
		--k: var(--k-repetition);
	}
	.k-restart {
		--k: var(--k-restart);
	}
	.k-overused {
		--k: var(--k-overused);
	}
	.axis .lane-track {
		border: 0;
		display: flex;
		justify-content: space-between;
		font-size: 0.75rem;
		color: var(--ink-2);
		height: auto;
	}

	.legend {
		list-style: none;
		display: grid;
		gap: 0.35rem;
		font-size: 0.875rem;
		color: var(--ink-2);
	}
	.legend .dd-k {
		color: var(--ink);
	}
	@media (max-width: 720px) {
		.legend {
			grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr));
			margin-bottom: 1rem;
		}
	}
	.sheet {
		background: var(--surface);
		border: 1px solid var(--line);
		border-radius: 8px;
		padding: clamp(1rem, 3vw, 2rem);
	}
	.transcript {
		font-size: 1.125rem;
		line-height: 1.95;
		max-width: 38em;
	}
	.ref {
		font: 700 0.6875rem/1 var(--mono);
		color: var(--ink-2);
		margin-left: 0.2em;
	}
	.coach-note {
		margin-top: 1rem;
		padding-top: 1rem;
		border-top: 1px solid var(--line);
		font-size: 0.9375rem;
		color: var(--ink-2);
	}
	.coach-note .dd-k {
		color: var(--ink);
	}

	.rubric {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(min(100%, 15rem), 1fr));
		gap: 0.5rem 2rem;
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
		font-size: 0.875rem;
		color: var(--ink-2);
	}
	.bar {
		display: flex;
		gap: 2px;
	}
	.bar i {
		width: 1.1rem;
		height: 0.5rem;
		background: var(--line);
	}
	.bar i.on {
		background: var(--ink);
	}
	.next {
		margin-top: 1.25rem;
	}
</style>
