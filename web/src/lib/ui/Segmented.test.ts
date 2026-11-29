import { fireEvent, render, screen } from '@testing-library/svelte';
import { expect, test, vi } from 'vitest';
import Segmented from './Segmented.svelte';

test('Segmented marks the chosen option pressed and reports a click', async () => {
	const onchange = vi.fn();
	render(Segmented, {
		label: 'Size',
		options: [
			{ value: 's', label: 'Small' },
			{ value: 'm', label: 'Medium' },
			{ value: 'l', label: 'Large' }
		],
		value: 'm',
		onchange
	});
	expect(screen.getByRole('group', { name: 'Size' })).toBeInTheDocument();
	expect(screen.getByRole('button', { name: 'Small' })).toHaveAttribute('aria-pressed', 'false');
	expect(screen.getByRole('button', { name: 'Medium' })).toHaveAttribute('aria-pressed', 'true');
	expect(screen.getByRole('button', { name: 'Large' })).toHaveAttribute('aria-pressed', 'false');
	await fireEvent.click(screen.getByRole('button', { name: 'Large' }));
	expect(onchange).toHaveBeenCalledWith('l');
});
