<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import {
		listSessions,
		type SessionList,
		type SessionListItem,
		type SessionQuery,
		type SessionStatus
	} from '#lib/api.ts';
	import { message, NETWORK_ERROR } from '#lib/errors.ts';
	import { attemptLabel, day, domainLabel, words } from '#lib/labels.ts';
	import { STATUS } from '#lib/status.ts';
	import { generations } from '#lib/today/latest.ts';
	import Button from '#lib/ui/Button.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import Tag from '#lib/ui/Tag.svelte';
	import { mmss } from '#lib/ui/kinds.ts';

	const PER_PAGE = 25;

	// The topic bank's formats and domains (diction_diary/topics/bank.py). No
	// endpoint lists them, and the backend refuses any other value.
	const FORMATS = ['opinion', 'story', 'explain', 'describe', 'argue', 'compare', 'hypothetical'];
	const DOMAINS = [
		'philosophy',
		'sports',
		'technology',
		'science',
		'history',
		'food',
		'travel',
		'arts_culture',
		'music',
		'business_economics',
		'psychology',
		'nature_environment',
		'everyday_life',
		'society',
		'language'
	];
	const STATUSES = Object.keys(STATUS) as SessionStatus[];
	type Sort = NonNullable<SessionQuery['sort']>;
	const SORTS: Sort[] = ['date', 'duration', 'wpm', 'fillers', 'score'];

	/** Everything the URL can hold. Filters are '' when unset. */
	type Query = {
		from: string;
		to: string;
		format: string;
		domain: string;
		status: string;
		sort: Sort;
		order: 'asc' | 'desc';
		page: number;
	};
	const FILTERS = ['from', 'to', 'format', 'domain', 'status'] as const;

	const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
	/** A real calendar day: 2026-02-30 rolls over to March in Date.UTC, so it fails the round trip. */
	function validDate(v: string): boolean {
		if (!ISO_DATE.test(v)) return false;
		const [y, m, d] = v.split('-').map(Number);
		const t = new Date(Date.UTC(y, m - 1, d));
		return t.getUTCFullYear() === y && t.getUTCMonth() === m - 1 && t.getUTCDate() === d;
	}
	/** Pages past this are a hand-edited link; the backend refuses them. */
	const MAX_PAGE = 1e9;

	/** The URL's query, keeping only values the backend accepts, so a stale or
	 * hand-edited link never turns into a 400. */
	function parse(p: Pick<URLSearchParams, 'get'>): Query {
		const pick = (name: string, ok: (v: string) => boolean) => {
			const v = p.get(name) ?? '';
			return ok(v) ? v : '';
		};
		const n = Number(p.get('page'));
		return {
			from: pick('from', validDate),
			to: pick('to', validDate),
			format: pick('format', (v) => FORMATS.includes(v)),
			domain: pick('domain', (v) => DOMAINS.includes(v)),
			status: pick('status', (v) => (STATUSES as string[]).includes(v)),
			sort: (SORTS as string[]).includes(p.get('sort') ?? '') ? (p.get('sort') as Sort) : 'date',
			order: p.get('order') === 'asc' ? 'asc' : 'desc',
			page: Number.isInteger(n) && n > 1 && n <= MAX_PAGE ? n : 1
		};
	}

	/** The canonical query string: empty filters and defaults left out. */
	function serialize(q: Query): string {
		const out = new URLSearchParams();
		for (const f of FILTERS) if (q[f] !== '') out.set(f, q[f]);
		if (q.sort !== 'date') out.set('sort', q.sort);
		if (q.order !== 'desc') out.set('order', q.order);
		if (q.page !== 1) out.set('page', String(q.page));
		return out.toString();
	}

	let query = $state<Query>(parse(page.url.searchParams));
	const search = $derived(serialize(query));
	const filtered = $derived(FILTERS.some((f) => query[f] !== ''));

	// A link to /history (the nav, back and forward) changes the URL under the page.
	$effect(() => {
		const next = parse(page.url.searchParams);
		if (serialize(next) !== untrack(() => search)) query = next;
	});

	/** Change the query and write it to the URL. A filter or sort change goes back to page 1. */
	function update(patch: Partial<Query>) {
		query = { ...query, page: 1, ...patch };
		goto(search ? `/history?${search}` : '/history', {
			replace: true,
			reset: false
		});
	}

	let list = $state<SessionList | null>(null);
	/** The canonical query `list` was loaded for. */
	let listFor: string | null = null;
	let loading = $state(false);
	let error = $state<string | null>(null);
	const gens = generations();

	async function load(q: Query) {
		const current = gens.next();
		loading = true;
		error = null;
		try {
			const next = await listSessions({
				from: q.from,
				to: q.to,
				format: q.format,
				domain: q.domain,
				status: q.status as SessionStatus,
				sort: q.sort,
				order: q.order,
				page: q.page,
				per_page: PER_PAGE
			});
			if (current()) {
				list = next;
				listFor = serialize(q);
			}
		} catch (e) {
			if (!current()) return;
			error =
				message(e) === NETWORK_ERROR
					? 'Could not reach the server.'
					: 'Could not load your sessions.';
			// Another query's rows would read as this one's under the new controls.
			if (serialize(q) !== listFor) {
				const inMain = document.activeElement?.closest('main') != null;
				list = null; // unmounts the filters and paging, so focus goes to Try again
				tick().then(() => {
					if (inMain || document.activeElement === document.body)
						document.getElementById('history-retry')?.focus();
				});
			}
		} finally {
			if (current()) loading = false;
		}
	}

	/** The latest load, which never rejects. */
	let loaded: Promise<void> = Promise.resolve();

	// Keyed on the canonical string, so the URL echoing a write back is no new request.
	$effect(() => {
		search;
		untrack(() => (loaded = load(query)));
	});
	$effect(() => gens.stop);

	/** `wide`: shown only from 900 px, so every metric column fits at tablet width. */
	const COLUMNS: { key: Sort | null; label: string; num?: boolean; wide?: boolean }[] = [
		{ key: 'date', label: 'Date' },
		{ key: null, label: 'Topic' },
		{ key: null, label: 'Format', wide: true },
		{ key: null, label: 'Attempt', wide: true },
		{ key: 'duration', label: 'Duration', num: true },
		{ key: 'wpm', label: 'WPM', num: true },
		{ key: 'fillers', label: 'Fillers/min', num: true },
		{ key: 'score', label: 'Score', num: true },
		{ key: null, label: 'Status' }
	];

	/**
	 * Focus falls to the body when the focused `control` vanishes or is disabled. Once the
	 * page has updated, move it to the first of `ids` that can take it; if none is on the
	 * page yet, try again once the new rows have loaded. `settle` waits for them first, for
	 * a control that only goes once they arrive. Call it straight after the update.
	 */
	async function refocus(control: EventTarget | null, ids: string[], settle = false) {
		if (!(control instanceof HTMLElement) || control !== document.activeElement) return;
		/** Whether focus needs no more help. */
		const place = () => {
			if (control.isConnected && !(control as HTMLButtonElement).disabled) return true;
			const at = document.activeElement;
			if (at !== null && at !== document.body && at !== control) return true; // moved on
			for (const id of ids) {
				const el = document.getElementById(id);
				if (el !== null && !(el as HTMLButtonElement).disabled) {
					el.focus();
					return true;
				}
			}
			return false;
		};
		await tick();
		if (!settle && place()) return;
		await loaded;
		await tick();
		place();
	}

	/** A new column sorts high to low first; the current one flips. */
	function sortBy(key: Sort) {
		if (query.sort === key) update({ order: query.order === 'desc' ? 'asc' : 'desc' });
		else update({ sort: key, order: 'desc' });
	}

	const STATUS_LABEL = (s: string) => STATUS[s as SessionStatus].label;

	function open(item: SessionListItem) {
		goto(`/sessions/${item.id}`);
	}
	/** Whether the event came through the row's own link, which navigates by itself. */
	const viaLink = (e: Event) => e.target instanceof Element && e.target.closest('a') !== null;

	function onrowclick(e: MouseEvent, item: SessionListItem) {
		if (viaLink(e)) return;
		open(item);
	}
	function onrowkey(e: KeyboardEvent, item: SessionListItem) {
		if (e.key !== 'Enter' || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
		if (viaLink(e)) return;
		e.preventDefault();
		open(item);
	}

	const range = $derived.by(() => {
		if (list === null || list.items.length === 0) return null;
		const start = (list.page - 1) * list.per_page + 1;
		return { start, end: start + list.items.length - 1 };
	});
	const lastPage = $derived(list === null ? 1 : Math.max(1, Math.ceil(list.total / list.per_page)));
</script>

<svelte:head>
	<title>History · Diction Diary</title>
</svelte:head>

{#snippet none()}<span aria-hidden="true">–</span><span class="sr-only">none</span>{/snippet}

<main class="mx-auto max-w-6xl px-4 pb-24 sm:px-8 lg:px-16">
	<h1 class="mt-12 mb-8 font-display text-step-5 leading-tight">History</h1>

	{#if list === null}
		{#if error !== null}
			<p class="notice">{error}</p>
			<Button id="history-retry" onclick={() => load(query)}>Try again</Button>
		{:else}
			<p class="text-ink-2">Loading your sessions…</p>
		{/if}
	{:else if list.total === 0 && !filtered}
		<p class="teach">No sessions yet. Your first one will appear here.</p>
	{:else}
		<form class="filters" aria-label="Filters" onsubmit={(e) => e.preventDefault()}>
			<label>
				<span>From</span>
				<input
					id="filter-from"
					type="date"
					value={query.from}
					max={query.to || undefined}
					onchange={(e) => update({ from: e.currentTarget.value })}
				/>
			</label>
			<label>
				<span>To</span>
				<input
					type="date"
					value={query.to}
					min={query.from || undefined}
					onchange={(e) => update({ to: e.currentTarget.value })}
				/>
			</label>
			<label>
				<span>Format</span>
				<select value={query.format} onchange={(e) => update({ format: e.currentTarget.value })}>
					<option value="">Any format</option>
					{#each FORMATS as f (f)}<option value={f}>{words(f)}</option>{/each}
				</select>
			</label>
			<label>
				<span>Domain</span>
				<select value={query.domain} onchange={(e) => update({ domain: e.currentTarget.value })}>
					<option value="">Any domain</option>
					{#each DOMAINS as d (d)}<option value={d}>{domainLabel(d)}</option>{/each}
				</select>
			</label>
			<label>
				<span>Status</span>
				<select value={query.status} onchange={(e) => update({ status: e.currentTarget.value })}>
					<option value="">Any status</option>
					{#each STATUSES as s (s)}<option value={s}>{STATUS_LABEL(s)}</option>{/each}
				</select>
			</label>
			{#if filtered}
				<Button
					variant="quiet"
					onclick={(e) => {
						update({ from: '', to: '', format: '', domain: '', status: '' });
						refocus(e.currentTarget, ['filter-from', 'history-retry']);
					}}>Clear filters</Button
				>
			{/if}
		</form>

		{#if error !== null}
			<div class="mb-6 flex flex-wrap items-center gap-x-5 gap-y-3">
				<p class="notice m-0">{error}</p>
				<Button id="history-retry" onclick={() => load(query)}>Try again</Button>
			</div>
		{/if}

		{#if list.items.length === 0}
			{#if list.total === 0}
				<p class="teach">No sessions match these filters.</p>
			{:else}
				<p class="teach">This page is past the last session.</p>
				<Button
					onclick={(e) => {
						update({ page: 1 });
						refocus(e.currentTarget, ['page-range', 'history-retry', 'filter-from'], true);
					}}>Go to the first page</Button
				>
			{/if}
		{:else}
			<!-- Scrolls sideways on narrow windows; focusable so keys can scroll it too. -->
			<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
			<div class="scroll" role="region" aria-label="Sessions" tabindex="0">
				<table aria-busy={loading}>
					<thead>
						<tr>
							{#each COLUMNS as c (c.label)}
								{@const active = c.key !== null && query.sort === c.key}
								<th
									scope="col"
									class:num={c.num}
									class:wide={c.wide}
									aria-sort={active
										? query.order === 'asc'
											? 'ascending'
											: 'descending'
										: undefined}
								>
									{#if c.key !== null}
										{@const key = c.key}
										<button type="button" class="sort" onclick={() => sortBy(key)}
											>{c.label}{#if active}<Icon
													name="arrow"
													class={query.order === 'asc' ? 'up' : 'down'}
												/>{/if}</button
										>
									{:else}
										{c.label}
									{/if}
								</th>
							{/each}
						</tr>
					</thead>
					<tbody>
						{#each list.items as s (s.id)}
							<!-- The row opens the session; its topic is also a real link (for a
							     new tab), kept out of the tab order so each row is one stop. -->
							<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
							<tr tabindex="0" onclick={(e) => onrowclick(e, s)} onkeydown={(e) => onrowkey(e, s)}>
								<td class="nowrap"><time datetime={s.date}>{day(s.date)}</time></td>
								<td class="topic">
									{#if s.topic}
										<a href="/sessions/{s.id}" tabindex="-1" title={s.topic.prompt}
											>{s.topic.prompt}</a
										>
									{:else}
										<a href="/sessions/{s.id}" tabindex="-1" class="gone"
											>Topic no longer in the bank</a
										>
									{/if}
								</td>
								<td class="nowrap wide">{s.topic ? words(s.topic.format) : ''}</td>
								<td class="nowrap wide">{attemptLabel(s.attempt)}</td>
								<td class="num"
									>{#if s.duration_s !== null}{mmss(s.duration_s)}{:else}{@render none()}{/if}</td
								>
								<td class="num"
									>{#if s.wpm !== null}{Math.round(s.wpm)}{:else}{@render none()}{/if}</td
								>
								<td class="num"
									>{#if s.fillers_per_min !== null}{s.fillers_per_min.toFixed(
											1
										)}{:else}{@render none()}{/if}</td
								>
								<td class="num"
									>{#if s.rubric_mean !== null}{s.rubric_mean.toFixed(
											1
										)}{:else}{@render none()}{/if}</td
								>
								<td><Tag tone={STATUS[s.status].tone}>{STATUS[s.status].label}</Tag></td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}

		{#if range !== null}
			<nav class="pages" aria-label="Pages">
				<Button
					id="page-prev"
					disabled={query.page <= 1}
					onclick={(e) => {
						update({ page: query.page - 1 });
						refocus(e.currentTarget, ['page-next', 'page-range']);
					}}>Previous</Button
				>
				<p id="page-range" class="m-0" aria-live="polite" tabindex="-1">
					{range.start}–{range.end} of {list.total}
				</p>
				<Button
					id="page-next"
					disabled={query.page >= lastPage}
					onclick={(e) => {
						update({ page: query.page + 1 });
						refocus(e.currentTarget, ['page-prev', 'page-range']);
					}}>Next</Button
				>
			</nav>
		{/if}
	{/if}
</main>

<style>
	.notice {
		margin-bottom: var(--space-4);
		padding-left: var(--space-4);
		border-left: 2px solid var(--accent);
	}
	.teach {
		max-width: var(--measure);
		color: var(--ink-2);
	}
	.filters {
		display: flex;
		flex-wrap: wrap;
		align-items: end;
		gap: var(--space-4) var(--space-5);
		margin-bottom: var(--space-6);
	}
	.filters label {
		display: grid;
		gap: var(--space-1);
	}
	.filters label > span {
		font: 600 var(--step--1) / 1.4 var(--face-serif);
		color: var(--ink-2);
	}
	/* The prep scratchpad's field treatment: Sheet, a Border outline, 8px corners. */
	input,
	select {
		font: 400 var(--step-0) / 1.3 var(--face-serif);
		color: var(--ink);
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--r-md);
		padding: var(--space-2) var(--space-3);
		min-height: 2.6rem;
		transition: border-color var(--dur-1) var(--ease-out);
	}
	input:hover,
	select:hover {
		border-color: var(--ink-2);
	}
	/* The padding keeps a focused row's outer ring inside the scroll clip. */
	.scroll {
		overflow-x: auto;
		padding: 5px;
		margin: -5px;
	}
	table {
		width: 100%;
		border-collapse: collapse;
		font-size: var(--step-0);
	}
	table[aria-busy='true'] tbody {
		opacity: 0.6;
		transition: opacity var(--dur-2) var(--ease-out);
	}
	th {
		text-align: left;
		font: 600 var(--step--1) / 1.4 var(--face-serif);
		color: var(--ink-2);
		padding: 0 var(--space-4) var(--space-2) 0;
		border-bottom: 1px solid var(--line);
		white-space: nowrap;
		vertical-align: bottom;
	}
	td {
		padding: var(--space-3) var(--space-4) var(--space-3) 0;
		border-bottom: 1px solid var(--line);
		vertical-align: middle;
	}
	th:last-child,
	td:last-child {
		padding-right: 0;
	}
	.num {
		text-align: right;
		font-variant-numeric: tabular-nums lining-nums;
		white-space: nowrap;
	}
	.nowrap {
		white-space: nowrap;
	}
	.sort {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		font: inherit;
		color: inherit;
		background: none;
		border: 0;
		padding: 0;
		cursor: pointer;
		text-decoration: underline;
		text-decoration-color: transparent;
		text-underline-offset: 0.25em;
		transition: text-decoration-color var(--dur-1) var(--ease-out);
	}
	.sort:hover {
		color: var(--ink);
		text-decoration-color: var(--border);
	}
	th[aria-sort] .sort {
		color: var(--ink);
	}
	.sort :global(.up) {
		transform: rotate(-90deg);
	}
	.sort :global(.down) {
		transform: rotate(90deg);
	}
	.num .sort {
		flex-direction: row-reverse;
	}
	tbody tr {
		cursor: pointer;
	}
	tbody tr:hover td {
		background: var(--surface);
	}
	tbody tr:focus-visible {
		outline: 2px solid var(--ink);
		/* Outside the row: the first cell has no left padding to sit inside. */
		outline-offset: 3px;
	}
	/* Fluid, so every metric column still fits beside it at tablet width. */
	.topic {
		max-width: clamp(8rem, 24vw, 22rem);
	}
	.topic a {
		display: block;
		overflow: hidden;
		white-space: nowrap;
		text-overflow: ellipsis;
		color: var(--ink);
		text-decoration: none;
	}
	tbody tr:hover .topic a {
		text-decoration: underline;
		text-decoration-color: var(--border);
		text-underline-offset: 0.25em;
	}
	.topic a.gone {
		color: var(--ink-3);
	}
	/* Below 900 px Format and Attempt leave (and leave the accessibility tree), and
	   cells tighten, so every metric column fits beside the topic at 768 px. */
	@media (max-width: 899.98px) {
		.wide {
			display: none;
		}
		th {
			padding-right: var(--space-2);
		}
		td {
			padding-right: var(--space-2);
		}
	}
	/* Phone width: two even columns, so the fields line up instead of ragging. */
	@media (max-width: 760px) {
		.filters {
			display: grid;
			grid-template-columns: repeat(2, minmax(0, 1fr));
			gap: var(--space-4);
		}
		.filters input,
		.filters select {
			width: 100%;
			min-width: 0;
		}
	}
	.pages {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-3) var(--space-5);
		margin-top: var(--space-6);
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink-2);
	}
</style>
