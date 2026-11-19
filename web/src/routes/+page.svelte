<script lang="ts">
	import { onMount } from 'svelte';
	import { getHealth, keepLoginCheck, type HealthReport } from '#lib/api.ts';
	import HealthPanel from '#lib/components/HealthPanel.svelte';
	import Button from '#lib/ui/Button.svelte';
	import MarginNote from '#lib/ui/MarginNote.svelte';
	import ThemeToggle from '#lib/ui/ThemeToggle.svelte';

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

<div class="mx-auto max-w-6xl px-4 pb-24 sm:px-8 lg:px-16">
	<header class="flex flex-wrap items-center justify-between gap-4 border-b border-line py-4">
		<p class="font-display text-step-1">Diction Diary</p>
		<ThemeToggle />
	</header>

	<div class="spread">
		<main class="min-w-0">
			<h1 class="mt-12 mb-3 font-display text-step-5 leading-tight">Getting ready</h1>
			<p class="mb-10 max-w-prose font-serif text-step-1 text-ink-2 italic">
				Everything needed to record, transcribe and review, checked on this Mac.
			</p>
			{#if error !== null}
				<p class="mb-6 border-l-2 border-accent pl-4">Could not reach the server: {error}</p>
			{/if}
			{#if report}
				<HealthPanel {report} />
			{:else if error === null}
				<p class="text-ink-2">Checking…</p>
			{/if}
			<div class="mt-10">
				<Button onclick={() => check(true)}>Re-check</Button>
			</div>
		</main>
		<aside class="margin" aria-label="Margin notes">
			<MarginNote lead="Before your first session" title="Every check has to pass">
				Recording stays off until ffmpeg, the transcription model, the data folder and your Claude
				login all work. Each failing check says how to fix it.
			</MarginNote>
		</aside>
	</div>
</div>

<style>
	.spread {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, var(--margin-col));
		gap: clamp(2rem, 5vw, 4.5rem);
	}
	.margin {
		min-width: 0;
		margin-top: var(--space-8);
		padding-left: var(--space-5);
		border-left: 1px solid var(--line);
	}
	@media (max-width: 760px) {
		.spread {
			grid-template-columns: minmax(0, 1fr);
		}
		.margin {
			margin-top: 0;
			padding: var(--space-5) 0 0;
			border-left: 0;
			border-top: 1px solid var(--line);
		}
	}
</style>
