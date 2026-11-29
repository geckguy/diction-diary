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
	import Segmented from './Segmented.svelte';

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

<Segmented label="Theme" options={choices} value={theme} onchange={choose} />
