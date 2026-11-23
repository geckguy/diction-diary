import { readFileSync } from 'node:fs';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { afterEach, expect, test, vi } from 'vitest';
import ThemeToggle, { THEME_KEY } from './ThemeToggle.svelte';

// A variable path keeps Vite from rewriting `new URL()` into an asset URL.
const read = (file: string) => readFileSync(new URL(file, import.meta.url), 'utf8');

afterEach(() => {
	vi.restoreAllMocks();
	try {
		localStorage.clear();
	} catch {
		/* storage may be blocked */
	}
	delete document.documentElement.dataset.theme;
});

test('THEME_KEY matches the pre-paint script in app.html', () => {
	const html = read('../../app.html');
	const keys = [...html.matchAll(/localStorage\.getItem\('([^']+)'\)/g)].map((m) => m[1]);
	expect(keys).toEqual([THEME_KEY]);
	expect(THEME_KEY).toBe('dd-theme');
});

test('ThemeToggle persists choice and sets data-theme', async () => {
	render(ThemeToggle);
	await fireEvent.click(screen.getByRole('button', { name: 'Dark' }));
	expect(document.documentElement.dataset.theme).toBe('dark');
	expect(localStorage.getItem(THEME_KEY)).toBe('dark');
	await fireEvent.click(screen.getByRole('button', { name: 'System' }));
	expect(document.documentElement.dataset.theme).toBeUndefined();
	expect(localStorage.getItem(THEME_KEY)).toBeNull();
});

test('ThemeToggle restores a saved choice', () => {
	localStorage.setItem(THEME_KEY, 'light');
	render(ThemeToggle);
	expect(document.documentElement.dataset.theme).toBe('light');
	expect(screen.getByRole('button', { name: 'Light' })).toHaveAttribute('aria-pressed', 'true');
});

test('ThemeToggle still switches when storage throws', async () => {
	vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
		throw new Error('blocked');
	});
	vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
		throw new Error('blocked');
	});
	render(ThemeToggle);
	expect(screen.getByRole('button', { name: 'System' })).toHaveAttribute('aria-pressed', 'true');
	await fireEvent.click(screen.getByRole('button', { name: 'Dark' }));
	expect(document.documentElement.dataset.theme).toBe('dark');
});
