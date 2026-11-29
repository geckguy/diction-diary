<script lang="ts">
	import { tick } from 'svelte';
	import {
		getNotebook,
		getNotebookVersion,
		type Notebook,
		type NotebookVersion
	} from '#lib/api.ts';
	import { message, NETWORK_ERROR } from '#lib/errors.ts';
	import { generations } from '#lib/today/latest.ts';
	import Button from '#lib/ui/Button.svelte';
	import MarginNote from '#lib/ui/MarginNote.svelte';

	let notebook = $state<Notebook | null>(null);
	let error = $state<string | null>(null);
	/** The older version on show; null shows the current one. */
	let shown = $state<NotebookVersion | null>(null);
	/** The version being fetched, or whose fetch failed. */
	let wanted = $state<number | null>(null);
	let versionError = $state<string | null>(null);

	const gens = generations();
	const why = (e: unknown, what: string) =>
		message(e) === NETWORK_ERROR ? 'Could not reach the server.' : `Could not load ${what}.`;

	async function load() {
		error = null;
		try {
			notebook = await getNotebook();
		} catch (e) {
			error = why(e, 'the notebook');
		}
	}
	$effect(() => {
		load();
		return gens.stop;
	});

	const versions = $derived(notebook === null ? [] : [...notebook.versions].reverse());
	const latest = $derived(versions[0]?.id ?? null);

	async function choose(id: number) {
		const current = gens.next();
		versionError = null;
		if (id === latest) {
			wanted = null;
			shown = null;
			return;
		}
		wanted = id;
		try {
			const v = await getNotebookVersion(id);
			if (current()) {
				shown = v;
				wanted = null;
			}
		} catch (e) {
			if (current()) versionError = why(e, 'that version');
		}
	}

	let statusEl = $state<HTMLElement | null>(null);

	async function backToCurrent() {
		gens.next(); // drop a version still on its way
		shown = null;
		wanted = null;
		versionError = null;
		// The button goes with the old version; keep focus on the line that replaces it.
		await tick();
		statusEl?.focus();
	}

	/** "24 Nov 2026, 12:33" in local time. */
	function stamp(iso: string): string {
		const t = new Date(iso);
		return Number.isNaN(t.getTime())
			? iso
			: t.toLocaleString('en-GB', {
					day: 'numeric',
					month: 'short',
					year: 'numeric',
					hour: '2-digit',
					minute: '2-digit'
				});
	}

	const onShow = $derived(shown?.id ?? latest);

	/** The margin lists the newest ten until asked for the rest. */
	const VISIBLE = 10;
	let showAll = $state(false);
	let listEl = $state<HTMLElement | null>(null);
	const listed = $derived(
		showAll || versions.findIndex((v) => v.id === onShow) >= VISIBLE
			? versions
			: versions.slice(0, VISIBLE)
	);

	async function revealAll() {
		showAll = true;
		// The button goes; keep focus on the first version it revealed.
		await tick();
		listEl?.querySelectorAll<HTMLElement>('.pick')[VISIBLE]?.focus();
	}
	const text = $derived(shown !== null ? shown.content : (notebook?.content ?? null));
</script>

<svelte:head>
	<title>Notebook · Diction Diary</title>
</svelte:head>

<div class="mx-auto max-w-6xl px-4 pb-24 sm:px-8 lg:px-16">
	<div class="spread" class:single={versions.length === 0}>
		<main class="min-w-0 pt-12">
			<h1 class="mb-3 font-display text-step-5 leading-tight">Notebook</h1>

			{#if notebook === null}
				{#if error !== null}
					<p class="notice">{error}</p>
					<Button onclick={load}>Try again</Button>
				{:else}
					<p class="text-ink-2">Loading the notebook…</p>
				{/if}
			{:else if notebook.content === null}
				<p class="teach">Your coach starts this notebook after your first review.</p>
			{:else}
				<div class="status">
					{#if shown !== null}
						<p class="m-0">The version from {stamp(shown.created_at)}.</p>
						<Button variant="quiet" onclick={backToCurrent}>Back to current</Button>
					{:else}
						<p class="m-0" tabindex="-1" bind:this={statusEl}>
							The coach’s notes on how you speak, rewritten after each review{#if versions[0]}. Last
								rewritten {stamp(versions[0].created_at)}{/if}.
						</p>
					{/if}
				</div>
				{#if versionError !== null && wanted !== null}
					{@const retry = wanted}
					<div class="mb-6 flex flex-wrap items-center gap-x-5 gap-y-3">
						<p class="notice m-0">{versionError}</p>
						<Button onclick={() => choose(retry)}>Try again</Button>
					</div>
				{/if}
				<!-- Plain text, never HTML: the coach writes Markdown, shown as written. -->
				<div class="notebook" aria-busy={wanted !== null && versionError === null}>{text}</div>
			{/if}
		</main>

		{#if versions.length > 0}
			<aside class="margin" aria-label="Versions">
				<MarginNote lead="Versions">
					<ul class="versions" bind:this={listEl}>
						{#each listed as v (v.id)}
							<li>
								<button
									type="button"
									class="pick"
									aria-current={v.id === onShow ? 'true' : undefined}
									onclick={() => choose(v.id)}>{stamp(v.created_at)}</button
								>
								{#if v.id === latest}<span class="now">current</span>{/if}
								{#if v.session_id !== null}
									<a class="session" href="/sessions/{v.session_id}"
										>session<span class="sr-only"> of {stamp(v.created_at)}</span></a
									>
								{/if}
							</li>
						{/each}
					</ul>
					{#if versions.length > VISIBLE && !showAll}
						<Button variant="quiet" class="show-all" onclick={revealAll}
							>Show all {versions.length} versions</Button
						>
					{/if}
				</MarginNote>
			</aside>
		{/if}
	</div>
</div>

<style>
	.spread {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, var(--margin-col));
		gap: clamp(2rem, 5vw, 4.5rem);
	}
	.spread.single {
		grid-template-columns: minmax(0, 1fr);
	}
	.margin {
		min-width: 0;
		margin-top: var(--space-8);
		padding-left: var(--space-5);
		border-left: 1px solid var(--line);
	}
	.notice {
		margin-bottom: var(--space-4);
		padding-left: var(--space-4);
		border-left: 2px solid var(--accent);
	}
	.teach {
		max-width: var(--measure);
		color: var(--ink-2);
	}
	.status {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: var(--space-2) var(--space-5);
		max-width: var(--measure);
		margin-bottom: var(--space-6);
		color: var(--ink-2);
	}
	/* The reading face at reading size, held to the measure, as written. */
	.notebook {
		max-width: var(--measure);
		font: 400 var(--step-1) / 1.5 var(--face-serif);
		white-space: pre-wrap;
		overflow-wrap: anywhere;
	}
	.notebook[aria-busy='true'] {
		opacity: 0.6;
		transition: opacity var(--dur-2) var(--ease-out);
	}
	.versions {
		list-style: none;
		margin: var(--space-2) 0 0;
		padding: 0;
		display: grid;
		gap: var(--space-2);
	}
	.versions li {
		display: flex;
		align-items: baseline;
		gap: var(--space-2);
		white-space: nowrap;
	}
	.pick {
		font: inherit;
		color: var(--ink);
		background: none;
		border: 0;
		padding: 0;
		cursor: pointer;
		text-align: left;
		text-decoration: underline;
		text-decoration-color: var(--border);
		text-underline-offset: 0.25em;
		transition: text-decoration-color var(--dur-1) var(--ease-out);
	}
	.pick:hover {
		text-decoration-color: var(--ink);
	}
	.pick[aria-current] {
		font-weight: 600;
		text-decoration: none;
	}
	/* A quiet button at the margin's size, so it reads with the dates above it. */
	.margin :global(.btn.show-all) {
		margin-top: var(--space-1);
		font-size: inherit;
	}
	.now {
		font-size: var(--step--2);
		color: var(--ink-2);
	}
	.session {
		margin-inline-start: auto;
		color: var(--ink-2);
		text-decoration-color: var(--border);
		text-underline-offset: 0.25em;
	}
	.session:hover {
		color: var(--ink);
		text-decoration-color: var(--ink);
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
