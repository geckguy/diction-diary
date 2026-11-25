<script lang="ts">
	import { tick } from 'svelte';
	import {
		ApiError,
		getSettings,
		putSettings,
		type Settings,
		type SettingsResponse
	} from '#lib/api.ts';
	import { message, NETWORK_ERROR } from '#lib/errors.ts';
	import { effortLabel, words } from '#lib/labels.ts';
	import { generations } from '#lib/today/latest.ts';
	import Button from '#lib/ui/Button.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import { mmss } from '#lib/ui/kinds.ts';

	type Key = keyof Settings;
	const KEYS: Key[] = [
		'model',
		'effort',
		'prep_seconds',
		'min_record_seconds',
		'target_record_seconds',
		'max_record_seconds',
		'short_warning_seconds'
	];
	type Length = Exclude<Key, 'model' | 'effort' | 'prep_seconds'>;
	const LENGTHS: { key: Length; label: string }[] = [
		{ key: 'min_record_seconds', label: 'Minimum' },
		{ key: 'target_record_seconds', label: 'Target' },
		{ key: 'max_record_seconds', label: 'Maximum' }
	];

	/** Why the server refused a field. A 400 names the field but not the rule, so
	 * each says the rule it is held to (diction_diary/settings.py). */
	const REFUSED: Record<Key, string> = {
		model: 'The server didn’t accept this model.',
		effort: 'The server didn’t accept this effort.',
		prep_seconds: 'Prep can be 0 to 15 minutes.',
		min_record_seconds:
			'The minimum must be 0:10 to 10:00, no shorter than the warning and no longer than the target.',
		target_record_seconds: 'The target must be 0:10 to 10:00, between the minimum and the maximum.',
		max_record_seconds: 'The maximum must be 0:30 to 10:00, and no shorter than the target.',
		short_warning_seconds: 'The warning must be 0:05 or more, and no longer than the minimum.'
	};
	const isKey = (k: string | undefined): k is Key => KEYS.includes(k as Key);

	/** Prep in minutes, without float noise: 90 s is "1.5", 100 s is "1.6667". */
	const minutes = (s: number) => String(Number((s / 60).toFixed(4)));

	/** Each field as its input shows it. */
	function texts(s: Settings): Record<Key, string> {
		return {
			model: s.model,
			effort: s.effort,
			prep_seconds: minutes(s.prep_seconds),
			min_record_seconds: mmss(s.min_record_seconds),
			target_record_seconds: mmss(s.target_record_seconds),
			max_record_seconds: mmss(s.max_record_seconds),
			short_warning_seconds: mmss(s.short_warning_seconds)
		};
	}

	type Parsed = { value: string | number } | { error: string };

	/** A field's text as the value PUT sends, or why it can't be sent. */
	function parse(key: Key, text: string): Parsed {
		const t = text.trim();
		if (key === 'model' || key === 'effort') return { value: t };
		if (key === 'prep_seconds') {
			const m = t === '' ? NaN : Number(t);
			if (!Number.isFinite(m)) return { error: 'Write it in minutes, like 5 or 1.5.' };
			const s = m * 60;
			if (Math.abs(s - Math.round(s)) > 1e-9)
				return { error: 'That isn’t a whole number of seconds. Try 1.5 for 1:30.' };
			if (s < 0 || s > 900) return { error: REFUSED.prep_seconds };
			return { value: Math.round(s) };
		}
		const hit = /^(\d+):(\d{2})$/.exec(t);
		if (hit === null || Number(hit[2]) >= 60)
			return { error: 'Write it as minutes and seconds, like 2:00.' };
		return { value: Number(hit[1]) * 60 + Number(hit[2]) };
	}

	let data = $state<SettingsResponse | null>(null);
	let loadError = $state<string | null>(null);
	/** The texts the last load or save left; a field differing from it is an edit. */
	let initial = $state<Record<Key, string> | null>(null);
	let values = $state<Record<Key, string> | null>(null);
	let errors = $state<Partial<Record<Key, string>>>({});
	let saving = $state(false);
	let saved = $state(false);
	let saveError = $state<string | null>(null);
	let statusEl = $state<HTMLElement>();

	const changed = $derived(
		initial === null || values === null ? [] : KEYS.filter((k) => values![k] !== initial![k])
	);

	const gens = generations();
	const why = (e: unknown, what: string) =>
		message(e) === NETWORK_ERROR ? 'Could not reach the server.' : `Could not ${what}.`;

	function baseline(res: SettingsResponse) {
		data = res;
		initial = texts(res.settings);
		values = { ...initial };
	}

	async function load() {
		const current = gens.next();
		loadError = null;
		try {
			const res = await getSettings();
			if (current()) baseline(res);
		} catch (e) {
			if (current()) loadError = why(e, 'load your settings');
		}
	}
	$effect(() => {
		load();
		return gens.stop;
	});

	/** An edit clears what the last save said about it. */
	function edited(key: Key) {
		if (errors[key] !== undefined) errors = { ...errors, [key]: undefined };
		saved = false;
		saveError = null;
	}

	async function focus(key: Key) {
		await tick();
		document.getElementById(key)?.focus();
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		if (data === null || values === null || saving || changed.length === 0) return;
		saved = false;
		saveError = null;
		const patch: Partial<Settings> = {};
		const found: Partial<Record<Key, string>> = {};
		for (const key of changed) {
			const p = parse(key, values[key]);
			if ('error' in p) found[key] = p.error;
			else if (p.value !== data.settings[key]) Object.assign(patch, { [key]: p.value });
		}
		errors = found;
		const bad = KEYS.find((k) => found[k] !== undefined);
		if (bad !== undefined) return focus(bad);
		if (Object.keys(patch).length === 0) {
			baseline(data); // e.g. "5.0" for 5: nothing to send
			return;
		}

		// Disabling the fields drops focus to the body. Once the save settles it goes to
		// "Saved" (Save is disabled again by then), to the refused field, or back where it was.
		let next = document.activeElement instanceof HTMLElement ? document.activeElement : null;
		saving = true;
		try {
			baseline(await putSettings(patch));
			saved = true;
			next = statusEl ?? null;
		} catch (err) {
			if (err instanceof ApiError && err.status === 400 && isKey(err.field)) {
				errors = { [err.field]: REFUSED[err.field] };
				next = null;
				focus(err.field);
			} else {
				saveError = why(err, 'save your settings');
			}
		} finally {
			saving = false;
			if (next !== null) tick().then(() => next?.focus());
		}
	}

	/** The ids that describe a field: its hints, then its error. */
	const described = (key: Key, ...hints: string[]) =>
		[...hints, errors[key] !== undefined ? `${key}-error` : ''].filter(Boolean).join(' ') ||
		undefined;
</script>

<svelte:head>
	<title>Settings · Diction Diary</title>
</svelte:head>

{#snippet fieldError(key: Key)}
	{#if errors[key] !== undefined}
		<p class="error" id="{key}-error">{errors[key]}</p>
	{/if}
{/snippet}

<main class="mx-auto max-w-6xl px-4 pb-24 sm:px-8 lg:px-16">
	<h1 class="mt-12 mb-3 font-display text-step-5 leading-tight">Settings</h1>

	{#if data === null || values === null}
		{#if loadError !== null}
			<p class="notice">{loadError}</p>
			<Button onclick={load}>Try again</Button>
		{:else}
			<p class="text-ink-2">Loading your settings…</p>
		{/if}
	{:else}
		<div class="column">
			<form onsubmit={save} novalidate>
				<section aria-labelledby="h-coach">
					<h2 id="h-coach">Coach</h2>
					<div class="field">
						<label for="model">Model</label>
						<select
							id="model"
							bind:value={values.model}
							onchange={() => edited('model')}
							disabled={saving}
							aria-invalid={errors.model !== undefined}
							aria-describedby={described('model', 'coach-hint')}
						>
							{#each data.choices.model as m (m)}<option value={m}>{words(m)}</option>{/each}
						</select>
						{@render fieldError('model')}
					</div>
					<div class="field">
						<label for="effort">Effort</label>
						<select
							id="effort"
							bind:value={values.effort}
							onchange={() => edited('effort')}
							disabled={saving}
							aria-invalid={errors.effort !== undefined}
							aria-describedby={described('effort', 'coach-hint')}
						>
							{#each data.choices.effort as m (m)}<option value={m}>{effortLabel(m)}</option>{/each}
						</select>
						{@render fieldError('effort')}
					</div>
					<p class="hint" id="coach-hint">
						Higher effort, a larger model or clips over about 2 minutes can push feedback past 90
						seconds.
					</p>
				</section>

				<section aria-labelledby="h-timing">
					<h2 id="h-timing">Prep and recording</h2>
					<div class="field">
						<label for="prep_seconds">Prep, in minutes</label>
						<input
							id="prep_seconds"
							class="short"
							inputmode="decimal"
							autocomplete="off"
							bind:value={values.prep_seconds}
							oninput={() => edited('prep_seconds')}
							disabled={saving}
							aria-invalid={errors.prep_seconds !== undefined}
							aria-describedby={described('prep_seconds', 'prep-hint')}
						/>
						<p class="hint" id="prep-hint">0 hides Prep.</p>
						{@render fieldError('prep_seconds')}
					</div>

					<fieldset class="field">
						<legend>Recording length</legend>
						<p class="hint" id="length-hint">Minutes and seconds, like 2:00.</p>
						<div class="lengths">
							{#each LENGTHS as { key, label } (key)}
								<div class="length">
									<label for={key}>{label}</label>
									<input
										id={key}
										class="short"
										autocomplete="off"
										bind:value={values[key]}
										oninput={() => edited(key)}
										disabled={saving}
										aria-invalid={errors[key] !== undefined}
										aria-describedby={described(key, 'length-hint')}
									/>
								</div>
							{/each}
						</div>
						{#each LENGTHS as { key } (key)}{@render fieldError(key)}{/each}
					</fieldset>

					<div class="field">
						<label for="short_warning_seconds">Short-recording warning</label>
						<input
							id="short_warning_seconds"
							class="short"
							autocomplete="off"
							bind:value={values.short_warning_seconds}
							oninput={() => edited('short_warning_seconds')}
							disabled={saving}
							aria-invalid={errors.short_warning_seconds !== undefined}
							aria-describedby={described('short_warning_seconds', 'warning-hint', 'length-hint')}
						/>
						<p class="hint" id="warning-hint">
							A take shorter than this asks whether to submit it anyway.
						</p>
						{@render fieldError('short_warning_seconds')}
					</div>
				</section>

				<div class="actions">
					<Button type="submit" disabled={changed.length === 0 || saving}>Save</Button>
					<p class="status" role="status" tabindex="-1" bind:this={statusEl}>
						{#if saved}<Icon name="check" /> Saved{/if}
					</p>
				</div>
				{#if saveError !== null}
					<p class="notice" role="alert">{saveError}</p>
				{/if}
			</form>

			<section aria-labelledby="h-fixed">
				<h2 id="h-fixed">Provider and transcriber</h2>
				<dl>
					<dt>Provider</dt>
					<dd>{data.fixed.provider}</dd>
					<dt>Transcriber</dt>
					<dd>{data.fixed.transcriber}</dd>
				</dl>
				<p class="hint">Set in config.toml; restart to change.</p>
			</section>
		</div>
	{/if}
</main>

<style>
	.column {
		max-width: var(--measure);
	}
	h2 {
		margin: var(--space-7) 0 var(--space-4);
		font: 400 var(--step-2) / 1.2 var(--face-display);
	}
	.field {
		display: grid;
		justify-items: start;
		gap: var(--space-1);
		margin: 0 0 var(--space-5);
		padding: 0;
		border: 0;
		min-width: 0;
	}
	label,
	legend,
	dt {
		font: 600 var(--step--1) / 1.4 var(--face-serif);
		color: var(--ink-2);
	}
	legend {
		padding: 0;
		margin-bottom: var(--space-1);
	}
	.hint {
		margin: 0;
		max-width: var(--measure);
		font-size: var(--step--1);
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
	select {
		min-width: 12rem;
	}
	input:hover:not(:disabled),
	select:hover:not(:disabled) {
		border-color: var(--ink-2);
	}
	/* Held while a save is in flight, so nothing typed is lost to the new baseline. */
	input:disabled,
	select:disabled {
		color: var(--ink-2);
		cursor: progress;
	}
	input[aria-invalid='true'],
	select[aria-invalid='true'] {
		border-color: var(--accent);
	}
	.short {
		width: 7rem;
		font-variant-numeric: tabular-nums lining-nums;
	}
	.lengths {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-3) var(--space-5);
		margin-top: var(--space-2);
	}
	.length {
		display: grid;
		gap: var(--space-1);
	}
	.error {
		margin: var(--space-1) 0 0;
		max-width: var(--measure);
		font-size: var(--step--1);
		color: var(--accent);
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-3) var(--space-5);
		margin-top: var(--space-6);
	}
	.status {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		margin: 0;
		color: var(--ok);
	}
	.notice {
		margin: var(--space-4) 0;
		padding-left: var(--space-4);
		border-left: 2px solid var(--accent);
	}
	dl {
		display: grid;
		grid-template-columns: max-content 1fr;
		align-items: baseline;
		gap: var(--space-2) var(--space-5);
		margin: 0 0 var(--space-3);
	}
	dd {
		margin: 0;
	}
</style>
