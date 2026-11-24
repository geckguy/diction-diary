<script lang="ts">
	// What each finding mark means. The samples use Highlight itself, so the
	// legend can never drift from the marks in a transcript.
	import Highlight from './Highlight.svelte';
	import { KINDS, kindInfo, type FindingKind } from './kinds.ts';

	let { kinds = [...KINDS] }: { kinds?: FindingKind[] } = $props();
</script>

<!-- role="list": Safari drops list semantics from a ul styled list-style: none. -->
<!-- svelte-ignore a11y_no_redundant_roles -->
<ul class="legend" role="list" aria-label="What the marks mean">
	{#each kinds as kind (kind)}
		<li>
			<span class="sample"><Highlight {kind} text={kindInfo[kind].sample} announce={false} /></span>
			<span class="label">{kindInfo[kind].label}</span>
			<span class="sr-only">({kindInfo[kind].line})</span>
			<span class="meaning">{kindInfo[kind].meaning}</span>
		</li>
	{/each}
</ul>

<style>
	/* One entry per row, in three shared columns (sample, label, meaning), so
	   every meaning starts at the same edge and wraps inside its own column. */
	.legend {
		list-style: none;
		margin: 0;
		padding: 0;
		display: grid;
		grid-template-columns: auto auto minmax(0, 1fr);
		gap: var(--space-2);
		font-size: var(--step--1);
		line-height: var(--leading-ui);
	}
	li {
		display: grid;
		grid-column: 1 / -1;
		grid-template-columns: subgrid;
		align-items: baseline;
	}
	.sample {
		font: 400 var(--step-0) / var(--leading-read) var(--face-serif);
	}
	.label {
		font-weight: 600;
	}
	.meaning {
		color: var(--ink-2);
	}
</style>
