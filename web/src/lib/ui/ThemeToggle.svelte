<script module lang="ts">
	/** Where the choice is saved. app.html's pre-paint script repeats this literal
	 * (it runs before any module loads); ThemeToggle.test.ts checks they match. */
	export const THEME_KEY = 'dd-theme';
</script>

<script lang="ts">
	// Light, dark or system. "System" removes data-theme so the page follows
	// prefers-color-scheme. The choice is saved, but the toggle works without
	// storage (private windows, blocked site data).
	import { onMount } from 'svelte';

	type Choice = 'light' | 'dark' | 'system';

	const choices: { value: Choice; label: string }[] = [
		{ value: 'light', label: 'Light' },
		{ value: 'dark', label: 'Dark' },
		{ value: 'system', label: 'System' }
	];
	let theme = $state<Choice>('system');

	function apply(t: Choice) {
		const html = document.documentElement;
		if (t === 'system') delete html.dataset.theme;
		else html.dataset.theme = t;
	}

	function choose(t: Choice) {
		theme = t;
		apply(t);
		try {
			if (t === 'system') localStorage.removeItem(THEME_KEY);
			else localStorage.setItem(THEME_KEY, t);
		} catch {
			// storage blocked: the choice lasts for this page only
		}
	}

	onMount(() => {
		let saved: string | null = null;
		try {
			saved = localStorage.getItem(THEME_KEY);
		} catch {
			saved = null;
		}
		theme = saved === 'light' || saved === 'dark' ? saved : 'system';
		apply(theme);
	});
</script>

<div class="toggle" role="group" aria-label="Theme">
	{#each choices as c (c.value)}
		<button type="button" aria-pressed={theme === c.value} onclick={() => choose(c.value)}
			>{c.label}</button
		>
	{/each}
</div>

<style>
	.toggle {
		display: inline-flex;
		gap: 2px;
		padding: 2px;
		border: 1px solid var(--line);
		border-radius: var(--r-pill);
	}
	button {
		font: 400 var(--step--1) / 1 var(--face-serif);
		color: var(--ink-2);
		background: none;
		border: 0;
		border-radius: var(--r-pill);
		padding: var(--space-2) var(--space-3);
		cursor: pointer;
		transition: background-color var(--dur-1) var(--ease-out);
	}
	button:hover {
		color: var(--ink);
	}
	button[aria-pressed='true'] {
		color: var(--ink);
		background: var(--raised);
		box-shadow: inset 0 0 0 1px var(--border);
	}
</style>
