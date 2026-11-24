import { fireEvent, render, screen } from '@testing-library/svelte';
import { expect, test, vi } from 'vitest';
import HealthPanel from './HealthPanel.svelte';

test('HealthPanel shows fix text for failing checks only', () => {
	render(HealthPanel, {
		report: {
			ok: false,
			checks: [
				{ name: 'ffmpeg', ok: false, detail: 'not found', fix: 'brew install ffmpeg' },
				{ name: 'data_dir', ok: true, detail: 'writable', fix: null }
			]
		}
	});
	expect(screen.getByText('brew install ffmpeg')).toBeInTheDocument();
	expect(screen.queryByText('writable')).toBeNull(); // passing checks collapse to a single "All good" line
});

test('HealthPanel collapses passing checks into one "All good" line', () => {
	render(HealthPanel, {
		report: {
			ok: false,
			checks: [
				{ name: 'ffmpeg', ok: false, detail: 'not found', fix: 'brew install ffmpeg' },
				{ name: 'claude_installed', ok: true, detail: '/usr/local/bin/claude', fix: null },
				{ name: 'data_dir', ok: true, detail: 'writable', fix: null }
			]
		}
	});
	expect(screen.getAllByText(/All good/)).toHaveLength(1);
	expect(screen.getByText(/All good/)).toHaveTextContent('claude_installed');
	expect(screen.getByText(/All good/)).toHaveTextContent('data_dir');
	expect(screen.queryByText('/usr/local/bin/claude')).toBeNull();
});

const modelErr = {
	ok: false,
	checks: [
		{ name: 'transcriber_model', ok: false, detail: 'error: out of memory', fix: 'See the log' }
	]
};

test('HealthPanel shows Try loading again when the model state is error', async () => {
	const onretrymodel = vi.fn();
	render(HealthPanel, { report: modelErr, modelState: 'error', onretrymodel });
	await fireEvent.click(screen.getByRole('button', { name: 'Try loading again' }));
	expect(onretrymodel).toHaveBeenCalledOnce();
});

test('HealthPanel offers no model retry unless the model state is error', () => {
	render(HealthPanel, {
		report: {
			ok: false,
			checks: [{ name: 'transcriber_model', ok: false, detail: 'downloading 42%', fix: 'Wait' }]
		},
		modelState: 'downloading',
		onretrymodel: vi.fn()
	});
	expect(screen.queryByRole('button', { name: 'Try loading again' })).toBeNull();
});
