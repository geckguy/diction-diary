import { createRawSnippet } from 'svelte';
import { render, screen } from '@testing-library/svelte';
import { afterEach, expect, test, vi } from 'vitest';

const nav = vi.hoisted(() => ({ url: new URL('http://127.0.0.1/') }));
vi.mock('$app/state', () => ({
	page: {
		get url() {
			return nav.url;
		}
	}
}));

import Layout from './+layout.svelte';

const child = createRawSnippet(() => ({ render: () => '<p>page body</p>' }));

function at(path: string) {
	nav.url = new URL(path, 'http://127.0.0.1');
	return render(Layout, { params: {}, data: {}, children: child });
}

afterEach(() => {
	nav.url = new URL('http://127.0.0.1/');
});

test('nav hidden on /record and marks current page', () => {
	const stats = at('/stats');
	const links = screen.getByRole('navigation', { name: 'Main' });
	expect(links).toBeInTheDocument();
	expect(screen.getByRole('link', { name: 'Stats' })).toHaveAttribute('aria-current', 'page');
	expect(screen.getByRole('link', { name: 'Today' })).not.toHaveAttribute('aria-current');
	stats.unmount();

	at('/record');
	expect(screen.queryByRole('navigation')).toBeNull();
	expect(screen.queryByRole('group', { name: 'Theme' })).toBeNull();
	expect(screen.getByText('page body')).toBeInTheDocument();
});

test('the header has the wordmark, every link and the theme toggle', () => {
	at('/');
	expect(screen.getByText('Diction Diary')).toHaveClass('font-display');
	const names = screen.getAllByRole('link').map((a) => [a.textContent, a.getAttribute('href')]);
	expect(names).toEqual([
		['Today', '/'],
		['History', '/history'],
		['Stats', '/stats'],
		['Notebook', '/notebook'],
		['Settings', '/settings']
	]);
	expect(screen.getByRole('link', { name: 'Today' })).toHaveAttribute('aria-current', 'page');
	expect(screen.getByRole('group', { name: 'Theme' })).toBeInTheDocument();
});

test('Today is current only on its own page, not on every path', () => {
	at('/history');
	expect(screen.getByRole('link', { name: 'Today' })).not.toHaveAttribute('aria-current');
	expect(screen.getByRole('link', { name: 'History' })).toHaveAttribute('aria-current', 'page');
});

test('a session is an entry in History, so History is current there', () => {
	at('/sessions/54');
	expect(screen.getByRole('link', { name: 'History' })).toHaveAttribute('aria-current', 'page');
	expect(screen.getByRole('link', { name: 'Today' })).not.toHaveAttribute('aria-current');
});

test('the nav comes before the theme toggle', () => {
	at('/');
	const nav = screen.getByRole('navigation', { name: 'Main' });
	const toggle = screen.getByRole('group', { name: 'Theme' });
	expect(nav.compareDocumentPosition(toggle) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});
