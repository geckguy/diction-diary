import { render, screen } from '@testing-library/svelte';
import { expect, test } from 'vitest';
import TimerArc from './TimerArc.svelte';

test('TimerArc exposes progress for screen readers', () => {
	// `target` is also a Svelte mount option, so these props go under `props`.
	render(TimerArc, { props: { elapsed: 75, target: 120, max: 180 } });
	expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '75');
});

test('TimerArc gives bounds and a readable value', () => {
	render(TimerArc, { props: { elapsed: 75.6, target: 120, max: 180 } });
	const bar = screen.getByRole('progressbar');
	expect(bar).toHaveAttribute('aria-valuemin', '0');
	expect(bar).toHaveAttribute('aria-valuemax', '180');
	expect(bar).toHaveAttribute('aria-valuenow', '75');
	expect(bar).toHaveAttribute('aria-valuetext', '1:15 of a 2:00 target');
});

test('TimerArc labels the 1:00 and 2:00 marks', () => {
	const { container } = render(TimerArc, { elapsed: 0 });
	expect(container).toHaveTextContent('1:00');
	expect(container).toHaveTextContent('2:00');
});
