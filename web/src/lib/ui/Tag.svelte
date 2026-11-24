<script lang="ts">
	// A short status label. Tone is carried by a symbol and text, not colour alone.
	import type { Snippet } from 'svelte';
	import Icon from './Icon.svelte';

	let { tone = 'neutral', children }: { tone?: 'neutral' | 'ok' | 'fail'; children: Snippet } =
		$props();
</script>

<span class="tag" data-tone={tone}
	>{#if tone === 'ok'}<Icon name="check" class="mark" />{:else if tone === 'fail'}<span
			class="mark"
			aria-hidden="true">!</span
		>{/if}{@render children()}</span
>

<style>
	.tag {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		font: 600 var(--step--1) / 1.2 var(--face-serif);
		color: var(--ink-2);
		border: 1px solid var(--line);
		border-radius: var(--r-pill);
		padding: 0.2rem var(--space-3);
		white-space: nowrap;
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
