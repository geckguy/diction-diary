import { fireEvent, render, screen } from '@testing-library/svelte';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { Notebook, NotebookVersion } from '#lib/api.ts';
import Page from './+page.svelte';

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });

let notebook: Notebook;
const older: NotebookVersion = {
	id: 1,
	session_id: 3,
	created_at: '2026-11-20T09:10:00+00:00',
	content: '## Habits\n- Opens with "um, so".'
};

beforeEach(() => {
	notebook = {
		content: '## Current focus\n- Start on the point.',
		versions: [
			{ id: 1, session_id: 3, created_at: older.created_at },
			{ id: 2, session_id: 4, created_at: '2026-11-24T09:10:00+00:00' }
		]
	};
	vi.stubGlobal(
		'fetch',
		vi.fn(async (url: string) => json(url.endsWith('/versions/1') ? older : notebook))
	);
});

afterEach(() => {
	vi.unstubAllGlobals();
});

/** The notebook text as shown, whitespace and all. */
const shown = () => document.querySelector('.notebook')?.textContent;

test('shows current and switches to a version', async () => {
	render(Page);
	await vi.waitFor(() => expect(shown()).toBe(notebook.content));

	const versions = screen.getAllByRole('button', { name: /2026/ });
	await fireEvent.click(versions[versions.length - 1]); // newest first: the oldest is last
	await vi.waitFor(() => expect(shown()).toBe(older.content));

	await fireEvent.click(screen.getByRole('button', { name: 'Back to current' }));
	expect(shown()).toBe(notebook.content);
	expect(screen.queryByRole('button', { name: 'Back to current' })).toBeNull();
});

test('content with <script> renders as text', async () => {
	notebook.content = '<script>window.hacked = 1</script><b>bold</b>';
	render(Page);
	await vi.waitFor(() => expect(shown()).toBe(notebook.content));
	expect(document.querySelector('.notebook script, .notebook b')).toBeNull();
});

test('empty state', async () => {
	notebook = { content: null, versions: [] };
	render(Page);
	expect(
		await screen.findByText('Your coach starts this notebook after your first review.')
	).toBeInTheDocument();
});

test('shows the newest ten versions until Show all', async () => {
	notebook.versions = Array.from({ length: 12 }, (_, i) => ({
		id: i + 1,
		session_id: null,
		created_at: `2026-11-${String(i + 1).padStart(2, '0')}T09:10:00+00:00`
	}));
	render(Page);
	const showAll = await screen.findByRole('button', { name: 'Show all 12 versions' });
	expect(screen.getAllByRole('button', { name: /2026/ })).toHaveLength(10);

	await fireEvent.click(showAll);
	const versions = screen.getAllByRole('button', { name: /2026/ });
	expect(versions).toHaveLength(12);
	expect(screen.queryByRole('button', { name: /Show all/ })).toBeNull();
	await vi.waitFor(() => expect(versions[10]).toHaveFocus());
});
