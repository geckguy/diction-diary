<script lang="ts">
	import type { HealthCheck, HealthReport } from '#lib/api.ts';
	import type { ModelState } from '#lib/health.svelte.ts';
	import Button from '#lib/ui/Button.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import Tag from '#lib/ui/Tag.svelte';

	let {
		report,
		modelState = null,
		modelProgress = null,
		onretrymodel
	}: {
		report: HealthReport;
		/** From the health store; `error` offers Try loading again. */
		modelState?: ModelState | null;
		/** 0–100 while the speech model downloads (the health store's modelProgress). */
		modelProgress?: number | null;
		/** Restarts the model load (the health store's retryModel). */
		onretrymodel?: () => void;
	} = $props();

	/** Each check's plain name as a heading and mid-sentence; never the backend's code. */
	const NAMES: Record<string, [string, string]> = {
		ffmpeg: ['ffmpeg', 'ffmpeg'],
		claude_installed: ['Claude Code', 'Claude Code'],
		claude_login: ['Claude login', 'Claude login'],
		transcriber_model: ['Speech model', 'speech model'],
		data_dir: ['Data folder', 'data folder']
	};
	const heading = (c: HealthCheck) => NAMES[c.name]?.[0] ?? c.name.replaceAll('_', ' ');
	const named = (c: HealthCheck) => NAMES[c.name]?.[1] ?? c.name.replaceAll('_', ' ');

	const isModel = (c: HealthCheck) => c.name === 'transcriber_model';
	/** Still under way rather than broken: a model on its way in, a login check not yet answered. */
	const pending = (c: HealthCheck) =>
		(isModel(c) &&
			(modelState === 'checking' || modelState === 'downloading' || modelState === 'loading')) ||
		(c.name === 'claude_login' && /^checking\b/.test(c.detail));

	/** The model's state word, said in words; every other detail shows as measured. */
	function detailOf(c: HealthCheck): string {
		if (!isModel(c)) return c.detail;
		switch (modelState) {
			case 'checking':
				return 'Looking for it on this Mac';
			case 'missing':
				return 'Not on this Mac yet';
			case 'loading':
				return 'Loading into memory';
			case 'error':
				return `Failed to load: ${c.detail.replace(/^error:?\s*/, '') || 'no reason given'}`;
			default:
				return c.detail;
		}
	}

	let failing = $derived(report.checks.filter((c) => !c.ok));
	let passing = $derived(report.checks.filter((c) => c.ok));
</script>

<!-- `code` spans in the backend's copy (`brew install ffmpeg`) set as code. -->
{#snippet prose(text: string)}
	{#each text.split('`') as part, i (i)}{#if i % 2 === 1}<code>{part}</code
			>{:else}{part}{/if}{/each}
{/snippet}

<section aria-label="Health" class="health">
	{#if failing.length > 0}
		<ul class="failing">
			{#each failing as check (check.name)}
				<li data-pending={pending(check) || undefined}>
					<p class="head">
						<strong class="name">{heading(check)}</strong>
						{#if pending(check)}
							<Tag>In progress</Tag>
						{:else}
							<Tag tone="fail">Needs a fix</Tag>
						{/if}
					</p>
					{#if isModel(check) && modelState === 'downloading'}
						<p class="download">
							<span class="detail"
								>Downloading the speech model{modelProgress === null
									? ''
									: `: ${modelProgress}%`}</span
							>
							{#if modelProgress !== null}
								<progress max="100" value={modelProgress} aria-label="Speech model download"
								></progress>
							{/if}
						</p>
					{:else}
						<span class="detail">{@render prose(detailOf(check))}</span>
					{/if}
					{#if check.fix}
						<p class="fix">{@render prose(check.fix)}</p>
					{/if}
					{#if isModel(check) && modelState === 'error' && onretrymodel}
						<div class="retry">
							<Button onclick={onretrymodel}>Try loading again</Button>
						</div>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
	{#if passing.length > 0}
		<p class="all-good">
			<Icon name="check" class="tick" />All good: {passing.map(named).join(', ')}
		</p>
	{/if}
</section>

<style>
	.health {
		display: grid;
		gap: var(--space-5);
	}
	.failing {
		list-style: none;
		margin: 0;
		padding: 0;
		display: grid;
		gap: var(--space-6);
	}
	.failing li {
		display: grid;
		gap: var(--space-1);
		padding-left: var(--space-4);
		border-left: 2px solid var(--accent);
	}
	/* Ember means failed; a check still under way keeps the plain rule. */
	.failing li[data-pending] {
		border-left-color: var(--line);
	}
	.head {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2) var(--space-3);
		margin: 0;
	}
	.name {
		font: 600 var(--step--1) / 1.3 var(--face-serif);
	}
	.detail {
		max-width: var(--measure);
		font: 400 var(--step-1) / 1.4 var(--face-serif);
		color: var(--ink-2);
	}
	.download {
		display: grid;
		gap: var(--space-2);
		margin: 0;
	}
	/* A flat bar in Ink on a Rule track; the browser's own is green in Chrome. */
	.download progress {
		appearance: none;
		width: 100%;
		height: 6px;
		border: 0;
		border-radius: var(--r-pill);
		background: var(--line);
		color: var(--ink);
		overflow: hidden;
	}
	.download progress::-webkit-progress-bar {
		background: var(--line);
	}
	.download progress::-webkit-progress-value {
		background: var(--ink);
	}
	.download progress::-moz-progress-bar {
		background: var(--ink);
	}
	.fix {
		margin: var(--space-1) 0 0;
		max-width: var(--measure);
	}
	code {
		font: 600 0.95em / 1 var(--face-serif);
		color: var(--ink);
	}
	.retry {
		margin-top: var(--space-2);
	}
	/* The tick sits on the first line's baseline when the list wraps. */
	.all-good {
		margin: 0;
		color: var(--ink-2);
	}
	.all-good :global(.tick) {
		display: inline;
		color: var(--ok);
		margin-right: var(--space-2);
		vertical-align: -0.05em;
	}
</style>
