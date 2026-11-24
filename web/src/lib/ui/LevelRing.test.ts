import { render, screen } from '@testing-library/svelte';
import { afterEach, expect, test, vi } from 'vitest';
import LevelRing from './LevelRing.svelte';

function reduceMotion(on: boolean) {
	vi.stubGlobal(
		'matchMedia',
		vi.fn((q: string) => ({
			matches: on && q.includes('reduce'),
			media: q,
			addEventListener: vi.fn(),
			removeEventListener: vi.fn()
		}))
	);
}

afterEach(() => vi.unstubAllGlobals());

test('LevelRing reports the mic level as a meter', () => {
	reduceMotion(false);
	render(LevelRing, { level: 0.42 });
	const meter = screen.getByRole('meter', { name: 'Microphone level' });
	expect(meter).toHaveAttribute('aria-valuenow', '42');
});

test('LevelRing avoids the Tailwind `ring` class, which would draw a box around it', () => {
	reduceMotion(false);
	render(LevelRing, { level: 0.42 });
	expect(screen.getByRole('meter', { name: 'Microphone level' })).not.toHaveClass('ring');
});

test('LevelRing grows with the level, but holds its size under reduced motion', () => {
	reduceMotion(false);
	const quiet = render(LevelRing, { level: 0.1 });
	const loud = render(LevelRing, { level: 0.9 });
	const r = (c: HTMLElement) => Number(c.querySelector('.level')?.getAttribute('r'));
	expect(r(loud.container)).toBeGreaterThan(r(quiet.container));

	reduceMotion(true);
	const a = render(LevelRing, { level: 0.1 });
	const b = render(LevelRing, { level: 0.9 });
	expect(r(a.container)).toBe(r(b.container));
});

test('LevelRing works where matchMedia is missing', () => {
	vi.stubGlobal('matchMedia', undefined);
	render(LevelRing, { level: 0.5 });
	expect(screen.getByRole('meter')).toBeInTheDocument();
});
