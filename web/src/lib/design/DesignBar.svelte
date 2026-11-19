<script lang="ts">
	// Theme switch and direction links for the temporary design routes.
	// "System" removes data-theme, so the page follows prefers-color-scheme.
	// The route page clears the attribute when you leave /design.

	let { current, name }: { current: string; name: string } = $props();

	type Choice = 'light' | 'dark' | 'system';
	const initial = document.documentElement.dataset.theme;
	let theme = $state<Choice>(initial === 'light' || initial === 'dark' ? initial : 'system');

	$effect(() => {
		const html = document.documentElement;
		if (theme === 'system') delete html.dataset.theme;
		else html.dataset.theme = theme;
	});
</script>

<nav class="bar" aria-label="Design directions">
	<span class="name">{name}</span>
	<span class="links">
		{#each ['a', 'a1', 'a2', 'a3', 'a2-d1', 'a2-d2', 'a2-d3', 'b', 'c'] as d (d)}
			<a href="/design/{d}" aria-current={d === current ? 'page' : undefined}>{d.toUpperCase()}</a>
		{/each}
	</span>
	<span class="theme" role="group" aria-label="Theme">
		{#each ['light', 'dark', 'system'] as const as t (t)}
			<button type="button" aria-pressed={theme === t} onclick={() => (theme = t)}>{t}</button>
		{/each}
	</span>
</nav>

<style>
	.bar {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.5rem 1rem;
		padding: 0.625rem 1rem;
		font:
			500 0.8125rem/1.3 system-ui,
			sans-serif;
		color: var(--ink-2);
		border-bottom: 1px solid var(--line);
	}
	.name {
		color: var(--ink);
		margin-right: auto;
	}
	.links,
	.theme {
		display: flex;
		gap: 0.25rem;
	}
	a,
	button {
		color: inherit;
		background: none;
		border: 1px solid transparent;
		border-radius: 4px;
		padding: 0.25rem 0.5rem;
		text-decoration: none;
		cursor: pointer;
		font: inherit;
		text-transform: capitalize;
	}
	a[aria-current='page'],
	button[aria-pressed='true'] {
		color: var(--ink);
		border-color: var(--ink-2);
	}
	a:focus-visible,
	button:focus-visible {
		outline: 2px solid var(--ink);
		outline-offset: 2px;
	}
</style>
