<script lang="ts">
	import { onMount } from 'svelte';
	import { getHealth, keepLoginCheck, type HealthReport } from '#lib/api.ts';
	import HealthPanel from '#lib/components/HealthPanel.svelte';

	// While something is failing (e.g. the model is still downloading), keep polling.
	// Polls are shallow when they can be: a deep check can start a real `claude -p`
	// login probe. They stay deep while the login check has not passed, because the
	// backend answers "checking" until its startup probe finishes, and the user may
	// log in after a failure; the backend caches the probe (at most one per 60 s).
	const POLL_MS = 3000;

	let report = $state<HealthReport | null>(null);
	let error = $state<string | null>(null);

	let seq = 0; // the latest check; older answers are dropped
	let timer: ReturnType<typeof setTimeout> | undefined;
	let stopped = false;

	function loginPending(r: HealthReport | null): boolean {
		return r === null || r.checks.some((c) => c.name === 'claude_login' && !c.ok);
	}

	/** One check, then the next poll while anything fails. Re-check calls this too. */
	async function check(deep: boolean) {
		const mine = ++seq;
		clearTimeout(timer);
		try {
			const next = await getHealth(deep);
			if (mine !== seq) return;
			report = keepLoginCheck(report, next);
			error = null;
		} catch (e) {
			if (mine !== seq) return;
			error = e instanceof Error ? e.message : String(e);
		}
		if (!stopped && (error !== null || !report?.ok)) {
			timer = setTimeout(() => check(loginPending(report)), POLL_MS);
		}
	}

	// onMount, not $effect: the poll loop reads `report`, which must not re-run it.
	onMount(() => {
		check(true);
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
	<button type="button" onclick={() => check(true)}>Re-check</button>
</main>
