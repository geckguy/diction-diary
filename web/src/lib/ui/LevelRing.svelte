<script lang="ts">
	// A breathing ring that shows the microphone is live. Under reduced motion it
	// holds its size and shows the level as one of five fixed shades instead
	// (0, ¼, ½, ¾ and full).
	import { reducedMotion } from './motion.svelte.ts';

	let {
		level,
		live = true,
		size = '14rem'
	}: {
		/** Input level, 0 to 1. */
		level: number;
		/** False while the mic is idle: the ring goes quiet. */
		live?: boolean;
		size?: string;
	} = $props();

	const motion = reducedMotion();
	const v = $derived(Math.min(1, Math.max(0, level)));
	const r = $derived(motion.reduced ? 84 : 66 + v * 40);
	const step = $derived(Math.ceil(v * 4) / 4);
</script>

<div
	class="level-ring"
	class:idle={!live}
	style="--size: {size}; --step: {step}"
	role="meter"
	aria-label="Microphone level"
	aria-valuemin={0}
	aria-valuemax={100}
	aria-valuenow={Math.round(v * 100)}
>
	<svg viewBox="0 0 240 240" aria-hidden="true">
		<circle class="echo" cx="120" cy="120" r={r + 14} />
		<circle class="level" class:stepped={motion.reduced} cx="120" cy="120" {r} />
	</svg>
</div>

<style>
	/* Not `.ring`: Tailwind reads that as its ring utility and draws a 1px box. */
	.level-ring {
		width: var(--size);
		aspect-ratio: 1;
	}
	svg {
		display: block;
		width: 100%;
		height: 100%;
	}
	.level {
		fill: color-mix(in oklab, var(--accent) 14%, transparent);
		stroke: var(--accent);
		stroke-width: 1.5;
	}
	.level.stepped {
		fill: color-mix(in oklab, var(--accent) calc(var(--step) * 30%), transparent);
	}
	.echo {
		fill: none;
		stroke: color-mix(in oklab, var(--accent) 30%, transparent);
		stroke-width: 1;
	}
	.idle .level,
	.idle .echo {
		stroke: var(--line);
		fill: none;
	}
</style>
