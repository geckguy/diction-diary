import { createRawSnippet } from 'svelte';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { expect, test, vi } from 'vitest';
import Button from './Button.svelte';

const text = (t: string) => createRawSnippet(() => ({ render: () => `<span>${t}</span>` }));

test('Button with an href is a link, and a disabled one is a disabled button', () => {
	const { unmount } = render(Button, {
		variant: 'primary',
		href: '/record',
		children: text('Speak now')
	});
	const a = screen.getByRole('link', { name: 'Speak now' });
	expect(a).toHaveAttribute('href', '/record');
	expect(a).toHaveClass('primary');
	unmount();
	render(Button, {
		variant: 'primary',
		href: '/record',
		disabled: true,
		children: text('Speak now')
	});
	expect(screen.getByRole('button', { name: 'Speak now' })).toBeDisabled();
	expect(screen.queryByRole('link')).toBeNull();
});

test('Button as a link forwards aria, data, class and onclick, but not type', async () => {
	const onclick = vi.fn((e: Event) => e.preventDefault());
	render(Button, {
		href: '/record',
		type: 'submit',
		class: 'wide',
		'aria-describedby': 'why',
		'data-test': 'go',
		onclick,
		children: text('Speak now')
	} as never);
	const a = screen.getByRole('link', { name: 'Speak now' });
	expect(a).toHaveAttribute('aria-describedby', 'why');
	expect(a).toHaveAttribute('data-test', 'go');
	expect(a).toHaveClass('btn', 'secondary', 'wide');
	expect(a.className).toMatch(/\bsvelte-[\w-]+/); // the scoped styles still apply
	expect(a).not.toHaveAttribute('type');
	expect(a).not.toHaveAttribute('disabled');
	await fireEvent.click(a);
	expect(onclick).toHaveBeenCalledOnce();
});

test('Button keeps its own classes beside a passed class', () => {
	render(Button, { variant: 'quiet', class: 'wide', children: text('Redo') });
	const b = screen.getByRole('button', { name: 'Redo' });
	expect(b).toHaveClass('btn', 'quiet', 'wide');
	expect(b.className).toMatch(/\bsvelte-[\w-]+/);
});
