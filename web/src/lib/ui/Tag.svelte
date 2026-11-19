<script lang="ts">
	// A short status label. Tone is carried by a symbol and text, not colour alone.
	import type { Snippet } from 'svelte';

	let { tone = 'neutral', children }: { tone?: 'neutral' | 'ok' | 'fail'; children: Snippet } =
		$props();
	const mark = { neutral: '', ok: '✓', fail: '!' };
</script>

<span class="tag" data-tone={tone}
	>{#if mark[tone]}<span class="mark" aria-hidden="true">{mark[tone]}</span
		>{/if}{@render children()}</span
>

<style>
	.tag {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		font: 600 var(--step--1) / 1.2 var(--face-sans);
		color: var(--ink-2);
		border: 1px solid var(--line);
		border-radius: var(--r-pill);
		padding: 0.2rem var(--space-3);
		white-space: nowrap;
	}
	.mark {
		font-family: var(--face-mono);
	}
	[data-tone='ok'] {
		color: var(--ok);
		border-color: color-mix(in oklab, var(--ok) 40%, transparent);
	}
	[data-tone='fail'] {
		color: var(--accent);
		border-color: color-mix(in oklab, var(--accent) 45%, transparent);
	}
</style>
