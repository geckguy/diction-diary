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
