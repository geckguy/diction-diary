import { render, screen, within } from '@testing-library/svelte';
import { expect, test } from 'vitest';
import Legend from './Legend.svelte';
import { KINDS, kindInfo } from './kinds.ts';

test('Legend renders every kind with its label', () => {
	render(Legend);
	const list = screen.getByRole('list', { name: 'What the marks mean' });
	const items = within(list).getAllByRole('listitem');
	expect(items).toHaveLength(KINDS.length);
	KINDS.forEach((kind, i) => {
		const item = items[i];
		expect(item).toHaveTextContent(kindInfo[kind].label);
		expect(item).toHaveTextContent(kindInfo[kind].meaning);
		// the sample word wears Highlight's own mark for that kind
		const mark = item.querySelector('mark');
		expect(mark).toHaveClass('hl', `k-${kind}`);
		expect(mark).toHaveTextContent(kindInfo[kind].sample);
	});
});

test('Legend names the line style for screen readers, once per kind', () => {
	render(Legend, { kinds: ['filler'] });
	const item = screen.getByRole('listitem');
	expect(item).toHaveTextContent(kindInfo.filler.line);
	// the sample mark does not also announce the kind
	expect(item.textContent?.match(/filler/g)).toHaveLength(1);
});

test('Legend shows only the kinds asked for, in the order given', () => {
	render(Legend, { kinds: ['hedge', 'filler'] });
	const items = screen.getAllByRole('listitem');
	expect(items).toHaveLength(2);
	expect(items[0]).toHaveTextContent('hedge');
	expect(items[1]).toHaveTextContent('filler');
});

test('Legend keeps its list role where list-style: none would drop it (Safari)', () => {
	render(Legend);
	expect(screen.getByRole('list', { name: 'What the marks mean' })).toHaveAttribute('role', 'list');
});
