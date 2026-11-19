import { fireEvent, render, screen } from '@testing-library/svelte';
import { afterEach, expect, test, vi } from 'vitest';
import ThemeToggle from './ThemeToggle.svelte';

afterEach(() => {
	vi.restoreAllMocks();
	try {
		localStorage.clear();
	} catch {
		/* storage may be blocked */
	}
	delete document.documentElement.dataset.theme;
});

test('ThemeToggle persists choice and sets data-theme', async () => {
	render(ThemeToggle);
	await fireEvent.click(screen.getByRole('button', { name: 'Dark' }));
	expect(document.documentElement.dataset.theme).toBe('dark');
	expect(localStorage.getItem('dd-theme')).toBe('dark');
	await fireEvent.click(screen.getByRole('button', { name: 'System' }));
	expect(document.documentElement.dataset.theme).toBeUndefined();
	expect(localStorage.getItem('dd-theme')).toBeNull();
});

test('ThemeToggle restores a saved choice', () => {
	localStorage.setItem('dd-theme', 'light');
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
