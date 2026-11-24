<script lang="ts">
	import type { HealthReport } from '#lib/api.ts';
	import type { ModelState } from '#lib/health.svelte.ts';
	import Button from '#lib/ui/Button.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import Tag from '#lib/ui/Tag.svelte';

	let {
		report,
		modelState = null,
		onretrymodel
	}: {
		report: HealthReport;
		/** From the health store; `error` offers Try loading again. */
		modelState?: ModelState | null;
		/** Restarts the model load (the health store's retryModel). */
		onretrymodel?: () => void;
	} = $props();

	let failing = $derived(report.checks.filter((c) => !c.ok));
	let passing = $derived(report.checks.filter((c) => c.ok));
</script>

<section aria-label="Health" class="health">
	{#if failing.length > 0}
		<ul class="failing">
			{#each failing as check (check.name)}
				<li>
					<p class="head">
						<strong class="name">{check.name}</strong>
						<Tag tone="fail">Needs a fix</Tag>
					</p>
					<span class="detail">{check.detail}</span>
					{#if check.fix}
						<p class="fix">{check.fix}</p>
					{/if}
					{#if check.name === 'transcriber_model' && modelState === 'error' && onretrymodel}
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
			<Icon name="check" class="tick" />All good: {passing.map((c) => c.name).join(', ')}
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
		gap: var(--space-5);
	}
	.failing li {
		display: grid;
		gap: var(--space-1);
		padding-left: var(--space-4);
		border-left: 2px solid var(--accent);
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
		font: 400 var(--step-1) / 1.4 var(--face-serif);
		color: var(--ink-2);
	}
	.fix {
		margin: var(--space-1) 0 0;
		max-width: var(--measure);
	}
	.retry {
		margin-top: var(--space-2);
	}
	.all-good {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		margin: 0;
		color: var(--ink-2);
	}
	.all-good :global(.tick) {
		color: var(--ok);
	}
</style>
