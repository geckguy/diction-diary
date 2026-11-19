<script lang="ts">
	// A note in the page margin: an italic lead, an optional title, a short body.
	import type { Snippet } from 'svelte';

	let { lead, title, children }: { lead: string; title?: string; children?: Snippet } = $props();
</script>

<div class="note">
	<p class="lead">{lead}</p>
	{#if title}<p class="title">{title}</p>{/if}
	{#if children}<div class="body">{@render children()}</div>{/if}
</div>

<style>
	.note {
		display: grid;
		gap: var(--space-1);
	}
	p {
		margin: 0;
	}
	.lead {
		font: italic 400 var(--step--1) / 1.4 var(--face-serif);
		color: var(--ink-2);
	}
	.title {
		font: italic 500 var(--step-2) / 1.2 var(--face-serif);
		color: var(--ink);
	}
	.body {
		font-size: var(--step--1);
		line-height: var(--leading-ui);
		color: var(--ink);
	}
</style>
