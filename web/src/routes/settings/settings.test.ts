import { fireEvent, render, screen } from '@testing-library/svelte';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { SettingsResponse } from '#lib/api.ts';
import Page from './+page.svelte';

const reply = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });

const current = (): SettingsResponse => ({
	settings: {
		model: 'opus',
		effort: 'medium',
		prep_seconds: 300,
		min_record_seconds: 60,
		target_record_seconds: 120,
		max_record_seconds: 180,
		short_warning_seconds: 20
	},
	fixed: { provider: 'claude_code', transcriber: 'crisper_turbo' },
	choices: { model: ['opus', 'sonnet', 'haiku'], effort: ['low', 'medium', 'high', 'xhigh'] }
});

let fetch: ReturnType<typeof vi.fn>;
/** What PUT /api/settings answers with, given the patch it was sent. */
let onPut: (patch: Record<string, unknown>) => Response;

/** The body of each PUT so far. */
const puts = () =>
	fetch.mock.calls
		.filter(([, init]) => init?.method === 'PUT')
		.map(([, init]) => JSON.parse(String(init.body)));

beforeEach(() => {
	onPut = (patch) => {
		const body = current();
		body.settings = { ...body.settings, ...patch };
		return reply(200, body);
	};
	fetch = vi.fn(async (_url: string, init?: RequestInit) =>
		init?.method === 'PUT' ? onPut(JSON.parse(String(init.body))) : reply(200, current())
	);
	vi.stubGlobal('fetch', fetch);
});

afterEach(() => {
	vi.unstubAllGlobals();
});

test('renders current values and choices', async () => {
	render(Page);
	const model = await screen.findByLabelText('Model');
	expect(model).toHaveValue('opus');
	expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual([
		'Opus',
		'Sonnet',
		'Haiku',
		'Low',
		'Medium',
		'High',
		'Extra high'
	]);
	expect(screen.getByLabelText('Effort')).toHaveValue('medium');
	expect(screen.getByLabelText('Prep, in minutes')).toHaveValue('5');
	expect(screen.getByLabelText('Minimum')).toHaveValue('1:00');
	expect(screen.getByLabelText('Target')).toHaveValue('2:00');
	expect(screen.getByLabelText('Maximum')).toHaveValue('3:00');
	expect(screen.getByLabelText('Short-recording warning')).toHaveValue('0:20');
	expect(
		screen.getByText(
			'Higher effort, a larger model or clips over about 2 minutes can push feedback past 90 seconds.'
		)
	).toBeInTheDocument();
});

test('sends only changed keys', async () => {
	render(Page);
	const save = await screen.findByRole('button', { name: 'Save' });
	expect(save).toBeDisabled();

	// A length the page can't parse stops at the field, with no PUT.
	const target = screen.getByLabelText('Target');
	await fireEvent.input(target, { target: { value: '1:75' } });
	await fireEvent.click(save);
	await vi.waitFor(() => expect(target).toHaveFocus());
	expect(target).toHaveAccessibleDescription(/Write it as minutes and seconds/);
	expect(puts()).toEqual([]);

	await fireEvent.change(screen.getByLabelText('Effort'), { target: { value: 'high' } });
	await fireEvent.input(screen.getByLabelText('Prep, in minutes'), { target: { value: '1.5' } });
	await fireEvent.input(screen.getByLabelText('Target'), { target: { value: '2:30' } });
	await fireEvent.click(save);

	await screen.findByText('Saved');
	expect(screen.getByRole('status')).toHaveFocus();
	expect(puts()).toEqual([{ effort: 'high', prep_seconds: 90, target_record_seconds: 150 }]);
	expect(save).toBeDisabled(); // the saved values are the new baseline
});

test('400 invalid_setting shows error at the named field', async () => {
	onPut = () => reply(400, { error: 'invalid_setting', field: 'max_record_seconds' });
	render(Page);
	const max = await screen.findByLabelText('Maximum');
	await fireEvent.input(max, { target: { value: '9:00' } });
	await fireEvent.click(screen.getByRole('button', { name: 'Save' }));

	await vi.waitFor(() => expect(max).toHaveAccessibleDescription(/no shorter than the target/));
	expect(screen.queryByText('Saved')).toBeNull();
});

test('provider and transcriber are read-only', async () => {
	render(Page);
	expect(await screen.findByText('claude_code')).toBeInTheDocument();
	expect(screen.getByText('crisper_turbo')).toBeInTheDocument();
	expect(screen.getByText('Set in config.toml; restart to change.')).toBeInTheDocument();
	expect(screen.queryByRole('textbox', { name: /provider|transcriber/i })).toBeNull();
	expect(screen.queryByRole('combobox', { name: /provider|transcriber/i })).toBeNull();
});
