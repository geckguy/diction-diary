<script lang="ts" generics="T extends string">
	// A small group of aria-pressed buttons, one per option (the theme toggle, the
	// Stats range). Plain buttons: Tab moves between them, Enter and Space choose.
	let {
		label,
		options,
		value,
		onchange
	}: {
		label: string;
		options: { value: T; label: string }[];
		value: T;
		onchange: (v: T) => void;
	} = $props();
</script>

<div class="segmented" role="group" aria-label={label}>
	{#each options as o (o.value)}
		<button type="button" aria-pressed={value === o.value} onclick={() => onchange(o.value)}
			>{o.label}</button
		>
	{/each}
</div>

<style>
	.segmented {
		display: inline-flex;
		gap: 2px;
		padding: 2px;
		border: 1px solid var(--line);
		border-radius: var(--r-pill);
	}
	/* A screen can widen the buttons: --seg-pad-x and --seg-min-h. */
	button {
		font: 400 var(--step--1) / 1 var(--face-serif);
		color: var(--ink-2);
		background: none;
		border: 0;
		border-radius: var(--r-pill);
		padding: var(--space-2) var(--seg-pad-x, var(--space-3));
		min-height: var(--seg-min-h, auto);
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
