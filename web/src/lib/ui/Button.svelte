<script lang="ts">
	// primary is the ember button and is kept for recording actions (Start,
	// Stop and submit). secondary is the everyday button; quiet reads as a link.
	import type { Snippet } from 'svelte';
	import type { HTMLButtonAttributes } from 'svelte/elements';

	let {
		variant = 'secondary',
		type = 'button',
		recording = false,
		children,
		...rest
	}: HTMLButtonAttributes & {
		variant?: 'primary' | 'secondary' | 'quiet';
		/** Show the recording dot (primary only). */
		recording?: boolean;
		children: Snippet;
	} = $props();
</script>

<button class={variant} {type} {...rest}
	>{#if recording}<span class="dot" aria-hidden="true"></span>{/if}{@render children()}</button
>

<style>
	button {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		font: 600 var(--step-0) / 1.2 var(--face-sans);
		cursor: pointer;
		border-radius: var(--r-pill);
		padding: var(--space-3) var(--space-5);
		transition:
			background-color var(--dur-1) var(--ease-out),
			border-color var(--dur-1) var(--ease-out);
	}
	button:disabled {
		cursor: not-allowed;
		opacity: 0.55;
	}
	.primary {
		background: var(--accent);
		color: var(--on-accent);
		border: 0;
	}
	.primary:hover:not(:disabled) {
		background: var(--accent-hover);
	}
	.secondary {
		background: var(--surface);
		color: var(--ink);
		border: 1px solid var(--border);
	}
	.secondary:hover:not(:disabled) {
		border-color: var(--ink-2);
	}
	.quiet {
		background: none;
		border: 0;
		color: var(--ink);
		font-weight: 500;
		padding: var(--space-2) 0;
		border-radius: var(--r-sm);
		text-decoration: underline;
		text-decoration-color: var(--border);
		text-underline-offset: 0.25em;
	}
	.quiet:hover:not(:disabled) {
		text-decoration-color: var(--ink);
	}
	.dot {
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: currentColor;
	}
</style>
