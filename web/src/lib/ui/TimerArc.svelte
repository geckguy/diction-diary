<script lang="ts">
	// The recording clock: a full circle is `max`, with marks at 1:00 and 2:00.
	// Wrap a LevelRing (or anything) inside it through children.
	import type { Snippet } from 'svelte';
	import { mmss } from './kinds.ts';
	import { polar } from './motion.svelte.ts';

	let {
		elapsed,
		target = 120,
		max = 180,
		marks = [60, 120],
		label = 'Recording time',
		children
	}: {
		/** Seconds recorded so far. */
		elapsed: number;
		target?: number;
		max?: number;
		marks?: number[];
		label?: string;
		/** Drawn in the centre, under the clock text (e.g. a LevelRing). */
		children?: Snippet;
	} = $props();

	const R = 140;
	const C = 2 * Math.PI * R;
	const frac = $derived(Math.min(1, Math.max(0, elapsed / max)));
	const now = $derived(Math.floor(Math.min(max, Math.max(0, elapsed))));
</script>

<div class="timer">
	<svg
		viewBox="0 0 360 360"
		role="progressbar"
		aria-label={label}
		aria-valuemin={0}
		aria-valuemax={max}
		aria-valuenow={now}
		aria-valuetext="{mmss(now)} of a {mmss(target)} target"
	>
		<circle class="track" cx="180" cy="180" r={R} />
		<circle
			class="progress"
			cx="180"
			cy="180"
			r={R}
			stroke-dasharray="{C * frac} {C}"
			transform="rotate(-90 180 180)"
		/>
		{#each marks as m (m)}
			{@const a = polar(180, 180, R - 9, m / max)}
			{@const b = polar(180, 180, R + 9, m / max)}
			{@const t = polar(180, 180, R + 24, m / max)}
			<line class="mark" x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
			<text class="mark-label" x={t.x} y={t.y}>{mmss(m)}</text>
		{/each}
	</svg>
	{#if children}<div class="centre">{@render children()}</div>{/if}
	<p class="clock" aria-hidden="true">
		<span class="num">{mmss(now)}</span>
		<span class="of">aim for {mmss(target)}</span>
	</p>
</div>

<style>
	.timer {
		position: relative;
		width: min(100%, 22rem);
		aspect-ratio: 1;
	}
	svg {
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
		transition: stroke-dasharray var(--dur-2) linear;
	}
	.mark {
		stroke: var(--ink-2);
		stroke-width: 1.5;
	}
	.mark-label {
		font: 400 13px var(--face-serif);
		fill: var(--ink-2);
		text-anchor: middle;
		dominant-baseline: middle;
	}
	/* The centre sits inside the arc: 360-unit viewBox, r=140 ring. */
	.centre {
		position: absolute;
		inset: 0;
		display: grid;
		place-items: center;
	}
	.clock {
		position: absolute;
		inset: 0;
		display: grid;
		place-content: center;
		justify-items: center;
		gap: var(--space-1);
		margin: 0;
	}
	.num {
		font: 400 var(--step-4) / 1 var(--face-display);
		font-variant-numeric: tabular-nums lining-nums;
	}
	.of {
		font-size: var(--step--1);
		color: var(--ink-2);
	}
</style>
