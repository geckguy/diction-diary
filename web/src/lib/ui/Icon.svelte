<script lang="ts">
	// The ✓ and → that no loaded face has, drawn in currentColor and sized in em
	// so they follow the text beside them. Always decorative: that text, or an
	// sr-only word, carries the meaning.
	let {
		name,
		class: cls
	}: {
		name: 'check' | 'arrow';
		class?: string;
	} = $props();
</script>

{#if name === 'check'}
	<svg class={cls} viewBox="0 0 16 16" width="0.85em" height="0.85em" aria-hidden="true"
		><path d="M3 8.5l3.2 3L13 4.5" stroke-width="2.2" /></svg
	>
{:else}
	<svg class={cls} viewBox="0 0 20 12" width="1.15em" height="1.4em" aria-hidden="true"
		><path d="M1 6h16M12 1.5L17.5 6 12 10.5" stroke-width="1.6" /></svg
	>
{/if}

<style>
	svg {
		flex: none;
		fill: none;
		stroke: currentColor;
		stroke-linecap: round;
		stroke-linejoin: round;
	}
</style>
