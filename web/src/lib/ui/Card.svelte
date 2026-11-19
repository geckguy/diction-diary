<script lang="ts">
	// A raised sheet for grouped content. Use sparingly: the journal page itself
	// is the default container, and a Card marks something set apart from it.
	import type { Snippet } from 'svelte';

	let {
		as = 'div',
		label,
		children
	}: {
		as?: 'div' | 'section' | 'article' | 'aside';
		/** Accessible name; gives a section its region role. */
		label?: string;
		children: Snippet;
	} = $props();
</script>

<svelte:element this={as} class="card" aria-label={label}>{@render children()}</svelte:element>

<style>
	.card {
		background: var(--surface);
		border: 1px solid var(--line);
		border-radius: var(--r-md);
		padding: var(--space-5);
	}
</style>
