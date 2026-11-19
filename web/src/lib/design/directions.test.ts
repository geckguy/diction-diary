import { fireEvent, render, screen } from '@testing-library/svelte';
import type { Component } from 'svelte';
import { afterEach, describe, expect, test, vi } from 'vitest';
import DirectionA from './DirectionA.svelte';
import DirectionB from './DirectionB.svelte';
import DirectionC from './DirectionC.svelte';

function stubMotion(reduce: boolean) {
	vi.stubGlobal(
		'matchMedia',
		vi.fn((query: string) => ({
			matches: reduce && query.includes('reduce'),
			media: query,
			addEventListener: vi.fn(),
			removeEventListener: vi.fn()
		}))
	);
	const raf = vi.fn(() => 1);
	vi.stubGlobal('requestAnimationFrame', raf);
	vi.stubGlobal('cancelAnimationFrame', vi.fn());
	return raf;
}

afterEach(() => {
	vi.unstubAllGlobals();
	delete document.documentElement.dataset.theme;
});

const all: [string, Component][] = [
	['A', DirectionA],
	['B', DirectionB],
	['C', DirectionC]
];

describe.each(all)('direction %s', (_, Direction) => {
	test('mocks the three screens with a timer and several finding kinds', () => {
		stubMotion(false);
		const { container } = render(Direction);
		for (const name of ['Today', 'Record', 'Feedback']) {
			expect(screen.getByRole('heading', { level: 2, name })).toBeInTheDocument();
		}
		expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '74');
		const kinds = new Set(
			[...container.querySelectorAll('[data-kind]')].map((e) => e.getAttribute('data-kind'))
		);
		expect(kinds.size).toBeGreaterThanOrEqual(4);
	});

	test('the theme switch sets and clears data-theme', async () => {
		stubMotion(false);
		render(Direction);
		await fireEvent.click(screen.getByRole('button', { name: 'dark' }));
		expect(document.documentElement.dataset.theme).toBe('dark');
		await fireEvent.click(screen.getByRole('button', { name: 'system' }));
		expect(document.documentElement.dataset.theme).toBeUndefined();
	});

	test('reduced motion stops the animation loop', () => {
		const raf = stubMotion(true);
		render(Direction);
		expect(raf).not.toHaveBeenCalled();
	});

	test('without reduced motion the level animates', () => {
		const raf = stubMotion(false);
		render(Direction);
		expect(raf).toHaveBeenCalled();
	});
});

describe.each(['a1', 'a2', 'a3'] as const)('direction A type system %s', (variant) => {
	test('renders with its own faces and the same structure', () => {
		stubMotion(false);
		const { container } = render(DirectionA, { variant });
		expect(screen.getByRole('progressbar')).toBeInTheDocument();
		const root = container.querySelector('.dd-root') as HTMLElement;
		expect(root.getAttribute('style')).not.toMatch(/Fraunces|Source Sans/);
		const link = document.head.querySelector('link[rel="stylesheet"][href*="fonts.googleapis"]');
		expect(link?.getAttribute('href')).not.toMatch(/Fraunces|Source\+Sans/);
	});
});

describe.each(['d1', 'd2', 'd3'] as const)('A2 dark palette %s', (dark) => {
	test('sets only the dark fallbacks, keeping the A2 type', () => {
		stubMotion(false);
		const { container } = render(DirectionA, { variant: 'a2', dark });
		const style = (container.querySelector('.dd-root') as HTMLElement).getAttribute('style');
		expect(style).toMatch(/--dark-bg: #/);
		expect(style).toMatch(/Young Serif/);
	});
});
