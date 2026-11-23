<script lang="ts">
	import HealthPanel from '#lib/components/HealthPanel.svelte';
	import { createHealth, NETWORK_ERROR } from '#lib/health.svelte.ts';
	import Button from '#lib/ui/Button.svelte';
	import MarginNote from '#lib/ui/MarginNote.svelte';

	// Today is a placeholder until Task 7; for now it is the health gate.
	const health = createHealth();
	const showPanel = $derived(health.report !== null && !health.report.ok);
</script>

<svelte:head>
	<title>Diction Diary</title>
</svelte:head>

<div class="mx-auto max-w-6xl px-4 pb-24 sm:px-8 lg:px-16">
	<div class="spread">
		<main class="min-w-0">
			<h1 class="mt-12 mb-3 font-display text-step-5 leading-tight">Today</h1>

			<div class="mt-8 mb-10">
				{#if health.canRecord}
					<a href="/record" class="start">Start recording</a>
				{:else}
					<Button variant="primary" disabled>Start recording</Button>
					{#if health.report !== null}
						<p class="mt-3 text-ink-2">Recording is off until the checks below pass.</p>
					{/if}
				{/if}
			</div>

			{#if health.error !== null}
				<p class="mb-6 border-l-2 border-accent pl-4">
					{#if health.error === NETWORK_ERROR}
						Could not reach the server.
					{:else}
						The server could not check health: {health.error}
					{/if}
				</p>
			{/if}

			{#if health.report === null}
				{#if health.error === null}<p class="text-ink-2">Checking…</p>{/if}
			{:else if showPanel}
				<h2 class="mb-3 font-display text-step-3">Getting ready</h2>
				{#if health.canRecord && health.coachWarning}
					<p class="mb-6 max-w-prose">
						You can record. The coach’s review waits until Claude works: each session keeps its
						transcript and analysis, and gets a Re-run review button.
					</p>
				{/if}
				<HealthPanel
					report={health.report}
					modelState={health.modelState}
					onretrymodel={() => health.retryModel()}
				/>
			{/if}

			{#if health.error !== null || showPanel}
				<div class="mt-10">
					<Button onclick={() => health.recheck()}>Re-check</Button>
				</div>
			{/if}
		</main>
		<aside class="margin" aria-label="Margin notes">
			<MarginNote lead="Before your first session" title="What recording needs">
				Recording needs ffmpeg, the data folder and the transcription model. Your Claude login is
				only needed for the coach’s review. Each failing check says how to fix it.
			</MarginNote>
		</aside>
	</div>
</div>

<style>
	.start {
		display: inline-flex;
		align-items: center;
		font: 600 var(--step-0) / 1.2 var(--face-sans);
		border-radius: var(--r-pill);
		padding: var(--space-3) var(--space-5);
		background: var(--accent);
		color: var(--on-accent);
		text-decoration: none;
		transition: background-color var(--dur-1) var(--ease-out);
	}
	.start:hover {
		background: var(--accent-hover);
	}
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
