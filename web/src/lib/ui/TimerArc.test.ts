import { render, screen } from '@testing-library/svelte';
import { expect, test } from 'vitest';
import TimerArc from './TimerArc.svelte';

test('TimerArc gives bounds and a readable value', () => {
	render(TimerArc, { props: { elapsed: 75.6, target: 120, max: 180 } });
	const bar = screen.getByRole('progressbar');
	expect(bar).toHaveAttribute('aria-valuemin', '0');
	expect(bar).toHaveAttribute('aria-valuemax', '180');
	expect(bar).toHaveAttribute('aria-valuenow', '75');
	expect(bar).toHaveAttribute('aria-valuetext', '1:15 of a 2:00 target');
});
