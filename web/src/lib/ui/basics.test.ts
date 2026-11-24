import { createRawSnippet } from 'svelte';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { expect, test, vi } from 'vitest';
import Button from './Button.svelte';
import MarginNote from './MarginNote.svelte';
import Tag from './Tag.svelte';
import Card from './Card.svelte';

const text = (t: string) => createRawSnippet(() => ({ render: () => `<span>${t}</span>` }));

test('Button renders its label, variant and click handler', async () => {
	const onclick = vi.fn();
	render(Button, { variant: 'primary', onclick, children: text('Start recording') });
	const b = screen.getByRole('button', { name: 'Start recording' });
	expect(b).toHaveAttribute('type', 'button');
	expect(b).toHaveClass('primary');
	await fireEvent.click(b);
	expect(onclick).toHaveBeenCalledOnce();
});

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

test('MarginNote shows its lead, title and body', () => {
	render(MarginNote, {
		lead: 'Yesterday’s focus',
		title: 'Land the first sentence',
		children: text('Open with your claim.')
	});
	expect(screen.getByText('Yesterday’s focus')).toBeInTheDocument();
	expect(screen.getByText('Land the first sentence')).toBeInTheDocument();
	expect(screen.getByText('Open with your claim.')).toBeInTheDocument();
});

test('Tag carries its tone', () => {
	render(Tag, { tone: 'fail', children: text('Needs a fix') });
	expect(screen.getByText('Needs a fix').closest('.tag')).toHaveAttribute('data-tone', 'fail');
});

test('Tag draws its tick as a hidden SVG, so its text is only the label', () => {
	render(Tag, { tone: 'ok', children: text('Done') });
	const tag = screen.getByText('Done').closest('.tag') as HTMLElement;
	expect(tag.textContent).toBe('Done');
	const svg = tag.querySelector('svg');
	expect(svg).toHaveAttribute('aria-hidden', 'true');
	expect(svg).toHaveClass('mark');
});

test('Card renders as the element asked for, with a label', () => {
	render(Card, { as: 'section', label: 'Health', children: text('inside') });
	expect(screen.getByRole('region', { name: 'Health' })).toHaveTextContent('inside');
});
