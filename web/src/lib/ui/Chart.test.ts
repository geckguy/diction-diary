import { render, screen } from '@testing-library/svelte';
import { afterEach, expect, test, vi } from 'vitest';
import Chart from './Chart.svelte';

const svg = () => document.createElementNS('http://www.w3.org/2000/svg', 'svg');

afterEach(() => {
	delete document.documentElement.dataset.theme;
});

test('renders svg with aria-label', () => {
	const { container } = render(Chart, { label: 'Words per minute', render: svg });
	expect(screen.getByRole('img', { name: 'Words per minute' })).toBeInTheDocument();
	expect(container.querySelector('svg')).not.toBeNull();
});

test('re-renders when data-theme changes', async () => {
	const draw = vi.fn((_: { width: number; colors: Record<string, string> }) => svg());
	render(Chart, { label: 'Words per minute', render: draw });
	expect(draw).toHaveBeenCalledTimes(1);
	expect(draw.mock.calls[0][0]).toMatchObject({ width: expect.any(Number), colors: {} });

	document.documentElement.dataset.theme = 'dark';
	await vi.waitFor(() => expect(draw).toHaveBeenCalledTimes(2));
});

test('shows empty text', () => {
	const draw = vi.fn(svg);
	render(Chart, { label: 'Words per minute', render: draw, empty: 'Appears after a session.' });
	expect(screen.getByText('Appears after a session.')).toBeInTheDocument();
	expect(screen.queryByRole('img')).toBeNull();
	expect(draw).not.toHaveBeenCalled();
});
