<script lang="ts">
	import type { HealthReport } from '#lib/api.ts';

	let { report }: { report: HealthReport } = $props();

	let failing = $derived(report.checks.filter((c) => !c.ok));
	let passing = $derived(report.checks.filter((c) => c.ok));
</script>

<section aria-label="Health">
	{#if failing.length > 0}
		<ul>
			{#each failing as check (check.name)}
				<li>
					<strong>{check.name}</strong>
					<span>{check.detail}</span>
					{#if check.fix}
						<p>{check.fix}</p>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
	{#if passing.length > 0}
		<p>All good: {passing.map((c) => c.name).join(', ')}</p>
	{/if}
</section>
