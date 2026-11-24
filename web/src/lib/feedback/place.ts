// Where a transcript mark's note opens: under its mark, moved left when it would
// pass the column's right edge, so it never widens the page (WCAG 1.4.10).

/**
 * How far to move a note from its mark, in whole pixels (negative is left).
 * `anchor` is the left edge of the mark's first line box, `width` the note's width
 * and `bounds` the column it must stay inside, all in viewport pixels. A note wider
 * than the column starts at the column's left edge.
 */
export function noteShift(o: {
	anchor: number;
	width: number;
	bounds: { left: number; right: number };
}): number {
	const { anchor, width, bounds } = o;
	let shift = Math.min(0, Math.floor(bounds.right - (anchor + width)));
	if (anchor + shift < bounds.left) shift = Math.ceil(bounds.left - anchor);
	return shift;
}
