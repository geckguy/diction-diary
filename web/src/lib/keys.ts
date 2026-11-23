// One rule for page-wide keyboard shortcuts: leave a key alone when the focused
// element uses it itself. Shared by the Today and Record screens so they can't drift.

/** Fields where every key is typing. contenteditable="false" is not a field. */
const FIELD =
	'input, textarea, select, [role="textbox"], [contenteditable]:not([contenteditable="false"])';
/** Controls that Space or Enter activate. */
const CONTROL = 'button, a[href], [role="button"], summary';

/** True when `key` pressed on `target` belongs to that element, not to a shortcut. */
export function ownsKey(target: EventTarget | null, key: string): boolean {
	if (!(target instanceof Element)) return false;
	if (target.closest(FIELD)) return true;
	return (key === ' ' || key === 'Enter') && target.closest(CONTROL) !== null;
}
