import { render, screen } from '@testing-library/svelte';
import { expect, test } from 'vitest';
import Highlight from './Highlight.svelte';
import { KINDS } from './kinds.ts';

test('Highlight encodes kind by class and data attribute', () => {
	render(Highlight, { kind: 'filler', text: 'um' });
	expect(screen.getByText('um')).toHaveAttribute('data-kind', 'filler');
	expect(screen.getByText('um')).toHaveClass('k-filler');
});

test('every finding kind renders with its own class', () => {
	for (const kind of KINDS) {
		render(Highlight, { kind, text: `w-${kind}` });
		expect(screen.getByText(`w-${kind}`)).toHaveClass(`k-${kind}`);
	}
});

test('Highlight names the kind for screen readers unless told not to', () => {
	const { container } = render(Highlight, { kind: 'hedge', text: 'I think' });
	expect(container).toHaveTextContent('I think (hedge)');
	const quiet = render(Highlight, { kind: 'hedge', text: 'maybe', announce: false });
	expect(quiet.container).not.toHaveTextContent('(hedge)');
});

/** Every place assistive tech could read text from: content plus naming attributes. */
function spoken(root: HTMLElement): string {
	const attrs = [...root.querySelectorAll('*')].flatMap((el) =>
		['title', 'aria-label', 'aria-description'].map((a) => el.getAttribute(a) ?? '')
	);
	return [root.textContent ?? '', ...attrs].join(' | ');
}
const count = (hay: string, needle: string) => hay.split(needle).length - 1;

test('Highlight note announced once', () => {
	const note = 'Pick one exact word.';
	const { container } = render(Highlight, { kind: 'overused', text: 'really', note });
	expect(count(spoken(container), note)).toBe(1);
	expect(container).toHaveTextContent('really (overused: Pick one exact word.)');
});

test('Highlight names its kind once when there is no note', () => {
	const { container } = render(Highlight, { kind: 'restart', text: 'I was' });
	expect(count(spoken(container), 'restart')).toBe(1);
});
