<script lang="ts">
	// The annotated transcript on the Feedback screen (Decision 6). Every word plays
	// from itself on click; each mark is one button whose note opens under it on
	// hover or keyboard focus, kept inside the column (WCAG 1.4.10).
	import type { Finding, Word } from '#lib/api.ts';
	import Highlight from '#lib/ui/Highlight.svelte';
	import { displayToken, type Segment } from './marks.ts';
	import { markLine } from './notes.ts';
	import { noteShift } from './place.ts';

	let {
		segments,
		findings,
		playable,
		onword,
		el = $bindable(null)
	}: {
		segments: Segment[];
		/** The session's findings, for each mark's confidence. */
		findings: Finding[];
		playable: boolean;
		/** A word was clicked: its transcript index. */
		onword: (index: number) => void;
		el?: HTMLElement | null;
	} = $props();

	/** The mark whose note Escape dismissed, until it loses focus or the pointer. */
	let dismissed = $state<number | null>(null);

	const fixed1 = (n: number) => n.toFixed(1);

	/** One handler for every word: a click plays from that word. Keyboard users get a
	 * tab stop per mark (Enter plays from its first word) and the audio controls,
	 * rather than one tab stop per word. */
	function onclick(e: MouseEvent) {
		if (!playable || !(e.target instanceof Element)) return;
		const w = e.target.closest<HTMLElement>('[data-idx]');
		if (w) onword(Number(w.dataset.idx));
	}

	/** Moves an opening note left as far as it must to stay inside the transcript. The
	 * note is already shown (the hover or focus style applies first), so its width is
	 * real; its left edge starts at the mark's first line box. */
	function place(e: Event) {
		const seg = e.currentTarget as HTMLElement;
		const note = seg.querySelector<HTMLElement>('.note');
		const first = seg.getClientRects()[0];
		if (!el || !note || !first) return;
		const col = el.getBoundingClientRect();
		const bounds = {
			left: Math.max(col.left, 0),
			right: Math.min(col.right, document.documentElement.clientWidth || col.right)
		};
		const width = note.getBoundingClientRect().width;
		seg.style.setProperty('--note-shift', `${noteShift({ anchor: first.left, width, bounds })}px`);
	}
</script>

{#snippet word(w: Word)}
	{@const tok = displayToken(w.text)}
	{#if tok.nonspeech}<span class="nonspeech" data-idx={w.index}>({tok.text})</span>{:else}<span
			data-idx={w.index}>{tok.text}</span
		>{/if}
{/snippet}

{#snippet segment(sg: Segment)}
	{#if sg.pauseBefore !== null}<span class="pause" aria-hidden="true"
			>·{fixed1(sg.pauseBefore)}s</span
		><span class="sr-only">(pause, {fixed1(sg.pauseBefore)} seconds)</span>{' '}{/if}
	{#if sg.display}
		{@const first = sg.words[0].index}
		<button
			type="button"
			class="seg"
			data-idx={first}
			data-state={sg.display.state}
			data-dismissed={dismissed === first ? '' : undefined}
			onkeydown={(e) => {
				if (e.key === 'Escape') dismissed = first;
			}}
			onfocus={place}
			onpointerenter={place}
			onblur={() => (dismissed = null)}
			onmouseleave={() => (dismissed = null)}
			><Highlight kind={sg.display.kind} announce={false}
				>{#each sg.words as w, i (w.index)}{#if i > 0}{' '}{/if}{@render word(w)}{/each}</Highlight
			><span class="note"
				>{#each sg.marks as m, i (i)}<span class="note-line">{markLine(m, findings)}</span
					>{/each}</span
			></button
		>
	{:else}
		{@render word(sg.words[0])}
	{/if}
{/snippet}

<!-- The click is delegated from every word. Keyboard users reach each mark
     as a button, and the recording through its own controls. -->
<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class="transcript" class:playable data-testid="transcript" bind:this={el} {onclick}>
	{#each segments as sg, i (i)}{#if i > 0}{' '}{/if}{@render segment(sg)}{/each}
</div>

<style>
	/* The transcript is the container its notes are sized against. */
	.transcript {
		container-type: inline-size;
		font: 400 var(--step-1) / var(--leading-read) var(--face-serif);
		text-wrap: pretty;
	}
	.transcript.playable :global([data-idx]) {
		cursor: pointer;
	}
	.transcript.playable :global(span[data-idx]:hover) {
		background: color-mix(in oklab, var(--ink) 8%, transparent);
		border-radius: var(--r-sm);
	}
	.nonspeech {
		font-size: var(--step--1);
		color: var(--ink-3);
	}
	.pause {
		font-size: var(--step--2);
		color: var(--ink-3);
	}
	.seg {
		position: relative;
		display: inline;
		font: inherit;
		color: inherit;
		background: none;
		border: 0;
		padding: 0;
		margin: 0;
		text-align: inherit;
		cursor: default;
	}
	.seg[data-state='rejected'] {
		color: var(--ink-2);
	}
	.seg[data-state='rejected'] :global(.hl) {
		text-decoration-color: var(--ink-3);
	}
	/* A mark's note is part of its button's name, so it is read once; it stays in
	   the accessibility tree, visually hidden until hover or keyboard focus. */
	.note {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
		white-space: nowrap;
	}
	/* Never wider than the transcript, and moved left by --note-shift (set as it
	   opens) when the mark sits too near the column's right edge. */
	.seg:hover .note,
	.seg:focus-visible .note {
		left: var(--note-shift, 0px);
		top: calc(100% + var(--space-1));
		z-index: 10;
		display: grid;
		gap: var(--space-1);
		width: max-content;
		max-width: min(20rem, 100cqi);
		height: auto;
		overflow: visible;
		clip-path: none;
		white-space: normal;
		padding: var(--space-2) var(--space-3);
		background: var(--raised);
		color: var(--ink);
		border: 1px solid var(--border);
		border-radius: var(--r-md);
		font: 400 var(--step--1) / var(--leading-ui) var(--face-serif);
		text-align: left;
	}
	.seg[data-dismissed] .note {
		width: 1px;
		height: 1px;
		padding: 0;
		border: 0;
		overflow: hidden;
		clip-path: inset(50%);
	}
	.note-line {
		display: block;
	}
</style>
