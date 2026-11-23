<script lang="ts">
	// A flagged span in a transcript. The kind shows as underline style and
	// colour, and (unless announce is false) as text for screen readers. There
	// is no title: it would read the kind and note a second time. A visible
	// hover or focus note belongs to the screen that shows the transcript.
	import type { Snippet } from 'svelte';
	import { kindInfo, type FindingKind } from './kinds.ts';

	let {
		kind,
		text,
		note,
		announce = true,
		children
	}: {
		kind: FindingKind;
		/** The flagged words. Pass `text` or children. */
		text?: string;
		/** A coach's note, read after the kind. */
		note?: string;
		announce?: boolean;
		children?: Snippet;
	} = $props();
</script>

<mark class="hl k-{kind}" data-kind={kind}
	>{#if children}{@render children()}{:else}{text}{/if}</mark
>{#if announce}<span class="sr-only">{` (${kindInfo[kind].label}${note ? `: ${note}` : ''})`}</span
	>{/if}

<style>
	.hl {
		background: none;
		color: inherit;
		text-decoration-line: underline;
		text-decoration-skip-ink: none;
		text-underline-offset: 0.3em;
		text-decoration-thickness: 2px;
		text-decoration-color: var(--k);
	}
	.k-filler {
		--k: var(--k-filler);
		text-decoration-style: wavy;
		text-decoration-thickness: 1.5px;
	}
	.k-hedge {
		--k: var(--k-hedge);
		text-decoration-style: dotted;
		text-decoration-thickness: 3px;
	}
	.k-repetition {
		--k: var(--k-repetition);
		text-decoration-style: double;
		text-decoration-thickness: 1.5px;
	}
	.k-restart {
		--k: var(--k-restart);
		text-decoration-style: dashed;
	}
	.k-overused {
		--k: var(--k-overused);
		text-decoration-style: solid;
		text-decoration-thickness: 3.5px;
		text-underline-offset: 0.22em;
	}
	/* The two rarer kinds move the line above the words, so they never
	   rely on thickness alone to differ from overused. */
	.k-starter {
		--k: var(--k-starter);
		text-decoration-line: overline;
		text-decoration-style: solid;
	}
	.k-other {
		--k: var(--k-other);
		text-decoration-line: underline overline;
		text-decoration-style: dotted;
		text-decoration-thickness: 2px;
	}
</style>
