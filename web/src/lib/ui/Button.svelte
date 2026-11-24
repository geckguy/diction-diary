<script lang="ts">
	// primary is the ember button and is kept for recording actions (Speak now,
	// Stop, Submit). secondary is the everyday button; quiet reads as a link.
	// With an href it is a link styled as a button, and gets every attribute but
	// `type` and `disabled`; a disabled one stays a real, disabled button, since a
	// link cannot be disabled.
	import type { Snippet } from 'svelte';
	import type { HTMLAnchorAttributes, HTMLButtonAttributes } from 'svelte/elements';

	let {
		variant = 'secondary',
		type = 'button',
		recording = false,
		href,
		class: cls,
		children,
		...rest
	}: HTMLButtonAttributes & {
		variant?: 'primary' | 'secondary' | 'quiet';
		/** Show the recording dot (primary only). */
		recording?: boolean;
		/** Render a link to here, unless disabled. */
		href?: string;
		children: Snippet;
	} = $props();

	const classes = $derived(['btn', variant, cls]);
	/** What a link can carry: everything but the button-only `disabled`. */
	const linkAttrs = $derived.by(() => {
		const { disabled: _, ...attrs } = rest;
		return attrs as HTMLAnchorAttributes;
	});
</script>

{#snippet label()}{#if recording}<span class="dot" aria-hidden="true"
		></span>{/if}{@render children()}{/snippet}

{#if href !== undefined && !rest.disabled}
	<a {...linkAttrs} class={classes} {href}>{@render label()}</a>
{:else}
	<button {...rest} class={classes} {type}>{@render label()}</button>
{/if}

<style>
	.btn {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		font: 600 var(--step-0) / 1.2 var(--face-sans);
		cursor: pointer;
		text-decoration: none;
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
