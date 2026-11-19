<script lang="ts">
	// Temporary review page for Task 16: three visual directions on fixture data.
	// Not linked from the health page; Step 5 deletes this route.
	import { onDestroy } from 'svelte';
	import { page } from '$app/state';
	import DirectionA from '#lib/design/DirectionA.svelte';
	import DirectionB from '#lib/design/DirectionB.svelte';
	import DirectionC from '#lib/design/DirectionC.svelte';

	const direction = $derived(page.params.direction);

	// The theme switch persists across directions; leaving /design clears it.
	onDestroy(() => delete document.documentElement.dataset.theme);
</script>

<svelte:head>
	<title>Design direction {direction?.toUpperCase()} · Diction Diary</title>
	<meta name="robots" content="noindex" />
</svelte:head>

{#if direction === 'a' || direction === 'a1' || direction === 'a2' || direction === 'a3'}
	{#key direction}<DirectionA variant={direction} />{/key}
{:else if direction === 'a2-d1' || direction === 'a2-d2' || direction === 'a2-d3'}
	{#key direction}<DirectionA variant="a2" dark={direction.slice(3) as 'd1' | 'd2' | 'd3'} />{/key}
{:else if direction === 'b'}
	<DirectionB />
{:else if direction === 'c'}
	<DirectionC />
{:else}
	<main style="padding: 2rem; font-family: system-ui, sans-serif">
		<p>
			No direction “{direction}”. Try <a href="/design/a">a</a>, <a href="/design/b">b</a> or
			<a href="/design/c">c</a>.
		</p>
	</main>
{/if}
