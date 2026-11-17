<script lang="ts">
	import { onMount } from 'svelte';
	import { getHealth, keepLoginCheck, type HealthReport } from '#lib/api.ts';
	import HealthPanel from '#lib/components/HealthPanel.svelte';

	// While something is failing (e.g. the model is still downloading), keep polling.
	// Polls are shallow: a deep check can start a real `claude -p` login probe, so
	// only the first load and Re-check ask for it, and polls keep its result.
	const POLL_MS = 3000;

	let report = $state<HealthReport | null>(null);
	let error = $state<string | null>(null);

	async function refresh(deep: boolean) {
		try {
			const next = await getHealth(deep);
			report = keepLoginCheck(report, next);
			error = null;
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		}
	}

	// onMount, not $effect: the poll loop reads `report`, which must not re-run it.
	onMount(() => {
		let timer: ReturnType<typeof setTimeout> | undefined;
		let stopped = false;
		async function tick(deep: boolean) {
			await refresh(deep);
			if (!stopped && (error !== null || !report?.ok)) {
				timer = setTimeout(() => tick(false), POLL_MS);
			}
		}
		tick(true);
		return () => {
			stopped = true;
			clearTimeout(timer);
		};
	});
</script>

<svelte:head>
	<title>Diction Diary</title>
</svelte:head>

<main>
	<h1>Diction Diary</h1>
	{#if error !== null}
		<p>Could not reach the server: {error}</p>
	{/if}
	{#if report}
		<HealthPanel {report} />
	{:else if error === null}
		<p>Checking…</p>
	{/if}
	<button type="button" onclick={() => refresh(true)}>Re-check</button>
</main>
