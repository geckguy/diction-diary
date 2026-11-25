<script module lang="ts">
	/** The tokens a chart can draw with, keyed by name without the leading `--`. SVG
	 * presentation attributes can't use var(), so each render gets the values. */
	export const CHART_TOKENS = [
		'ink',
		'ink-2',
		'ink-3',
		'line',
		'bg',
		'accent',
		'k-filler',
		'k-hedge',
		'k-repetition',
		'k-restart',
		'k-overused',
		'k-starter',
		'k-other'
	] as const;

	/** The width a chart draws at before anything has been measured (no layout). */
	const FALLBACK_WIDTH = 640;
</script>

<script lang="ts">
	// A chart drawn by a caller's render function (Observable Plot on Stats), at the
	// box's width and in the current theme's colours. It draws again when the box
	// is resized or the theme changes. Plot itself stays out of this component.

	type Render = (o: { width: number; colors: Record<string, string> }) => SVGElement | HTMLElement;

	let { label, render, empty }: { label: string; render: Render; empty?: string } = $props();

	let box: HTMLDivElement;
	let host = $state<HTMLDivElement>();
	let width = $state(FALLBACK_WIDTH);
	/** Bumped whenever the theme may have changed. */
	let theme = $state(0);

	function readColors(): Record<string, string> {
		const css = getComputedStyle(document.documentElement);
		const out: Record<string, string> = {};
		for (const t of CHART_TOKENS) out[t] = css.getPropertyValue(`--${t}`).trim();
		return out;
	}

	$effect(() => {
		width = Math.round(box.clientWidth) || FALLBACK_WIDTH;
		const cleanups: (() => void)[] = [];

		if (typeof ResizeObserver === 'function') {
			const ro = new ResizeObserver(([entry]) => {
				const w = Math.round(entry.contentRect.width);
				if (w > 0 && w !== width) width = w;
			});
			ro.observe(box);
			cleanups.push(() => ro.disconnect());
		}

		const mo = new MutationObserver(() => theme++);
		mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
		cleanups.push(() => mo.disconnect());

		if (typeof window.matchMedia === 'function') {
			const mq = window.matchMedia('(prefers-color-scheme: dark)');
			const on = () => theme++;
			mq.addEventListener?.('change', on);
			cleanups.push(() => mq.removeEventListener?.('change', on));
		}

		return () => cleanups.forEach((c) => c());
	});

	$effect(() => {
		if (!host) return;
		theme;
		host.replaceChildren(render({ width, colors: readColors() }));
	});
</script>

<div class="chart" bind:this={box}>
	{#if empty}
		<p class="teach">{empty}</p>
	{:else}
		<div bind:this={host} role="img" aria-label={label}></div>
	{/if}
</div>

<style>
	.chart {
		min-width: 0;
	}
	.chart :global(svg) {
		display: block;
		max-width: 100%;
		height: auto;
		overflow: visible;
	}
	.teach {
		margin: 0;
		max-width: var(--measure);
		font-size: var(--step--1);
		color: var(--ink-2);
	}
</style>
