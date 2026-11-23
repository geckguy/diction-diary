import { afterEach, expect, test } from 'vitest';
import { initial, keyEvent, next, type FlowEvent, type FlowState, type Limits } from './flow.ts';

const limits: Limits = {
	prep_seconds: 60,
	min_record_seconds: 30,
	target_record_seconds: 90,
	max_record_seconds: 180,
	short_warning_seconds: 20
};

const run = (s: FlowState, ...events: FlowEvent[]) =>
	events.reduce((a, e) => next(a, e, limits), s);
const tick = (dt: number): FlowEvent => ({ type: 'TICK', dt });

afterEach(() => {
	document.body.innerHTML = '';
});

test('prep → countdown → recording', () => {
	let s = initial(limits, true);
	expect(s).toEqual({ phase: 'prep', prepLeft: 60, count: 3, elapsed: 0, error: null });
	s = run(s, tick(59.5));
	expect(s.phase).toBe('prep');
	expect(s.prepLeft).toBeCloseTo(0.5);
	s = run(s, tick(0.5));
	expect(s.phase).toBe('countdown');
	expect(s.count).toBe(3);
	s = run(s, tick(1), tick(1));
	expect(s.phase).toBe('countdown');
	expect(Math.ceil(s.count)).toBe(1);
	s = run(s, tick(1));
	expect(s.phase).toBe('recording');
	expect(s.elapsed).toBe(0);
	s = run(s, tick(2.5));
	expect(s.elapsed).toBeCloseTo(2.5);
});

test('prep can be ended early; no prep when not asked or prep_seconds is 0', () => {
	expect(run(initial(limits, true), { type: 'SPEAK' }).phase).toBe('countdown');
	expect(initial(limits, false).phase).toBe('ready');
	expect(initial({ ...limits, prep_seconds: 0 }, true).phase).toBe('ready');
	expect(run(initial(limits, false), { type: 'PREP' }).phase).toBe('prep');
	const noPrep = { ...limits, prep_seconds: 0 };
	expect(next(initial(noPrep, false), { type: 'PREP' }, noPrep).phase).toBe('ready');
	expect(run(initial(limits, false), { type: 'SPEAK' }).phase).toBe('countdown');
});

test('auto-stop at max', () => {
	let s = run(initial(limits, false), { type: 'SPEAK' }, tick(3));
	expect(s.phase).toBe('recording');
	s = run(s, tick(179.9));
	expect(s.phase).toBe('recording');
	s = run(s, tick(0.5));
	expect(s.phase).toBe('review');
	expect(s.elapsed).toBe(180);
	// Ticks after the stop change nothing.
	expect(run(s, tick(5))).toEqual(s);
});

test('stop under short_warning → short', () => {
	const rec = run(initial(limits, false), { type: 'SPEAK' }, tick(3));
	const short = run(rec, tick(19.9), { type: 'STOP' });
	expect(short.phase).toBe('short');
	expect(run(short, { type: 'SUBMIT' }).phase).toBe('short'); // only Submit anyway
	expect(run(short, { type: 'SUBMIT_ANYWAY' }).phase).toBe('uploading');
	expect(run(rec, tick(20), { type: 'STOP' }).phase).toBe('review');
});

test('redo from review resets elapsed', () => {
	const review = run(initial(limits, false), { type: 'SPEAK' }, tick(3), tick(45), {
		type: 'STOP'
	});
	expect(review.phase).toBe('review');
	const redone = run(review, { type: 'REDO' });
	expect(redone).toEqual({ phase: 'ready', prepLeft: 60, count: 3, elapsed: 0, error: null });
	for (const from of [
		run(review, { type: 'REDO' }, { type: 'SPEAK' }, tick(3), tick(4)), // recording
		run(review, { type: 'REDO' }, { type: 'SPEAK' }, tick(3), tick(4), { type: 'STOP' }) // short
	]) {
		expect(run(from, { type: 'REDO' })).toEqual(redone);
	}
});

test('UPLOAD_FAIL keeps phase upload_failed and SUBMIT retries', () => {
	const review = run(initial(limits, false), { type: 'SPEAK' }, tick(3), tick(45), {
		type: 'STOP'
	});
	let s = run(review, { type: 'SUBMIT' });
	expect(s.phase).toBe('uploading');
	s = run(s, { type: 'UPLOAD_FAIL', error: 'internal' });
	expect(s).toMatchObject({ phase: 'upload_failed', error: 'internal', elapsed: 45 });
	expect(run(s, tick(10))).toEqual(s);
	s = run(s, { type: 'SUBMIT' });
	expect(s).toMatchObject({ phase: 'uploading', error: null, elapsed: 45 });
	expect(run(s, { type: 'UPLOAD_OK' }).phase).toBe('uploading');
	// Redo is still a way out after a failure.
	expect(run(s, { type: 'UPLOAD_FAIL', error: 'x' }, { type: 'REDO' }).phase).toBe('ready');
});

test('MIC_LOST follows the short-take rule with audio, and drops a take without', () => {
	const rec = run(initial(limits, false), { type: 'SPEAK' }, tick(3), tick(8));
	// The normal STOP rule: under short_warning_seconds is short, otherwise review.
	expect(run(rec, { type: 'MIC_LOST', captured: true })).toMatchObject({
		phase: 'short',
		elapsed: 8
	});
	expect(run(rec, tick(12), { type: 'MIC_LOST', captured: true })).toMatchObject({
		phase: 'review',
		elapsed: 20
	});
	expect(run(rec, { type: 'MIC_LOST', captured: false })).toEqual(initial(limits, false));
	const review = run(rec, { type: 'STOP' });
	expect(run(review, { type: 'MIC_LOST', captured: true })).toEqual(review);
});

test('keyEvent ignores keys in textarea/input/select', () => {
	for (const tag of ['textarea', 'input', 'select']) {
		const field = document.createElement(tag);
		document.body.append(field);
		expect(keyEvent('recording', 'r', field)).toBeNull();
		expect(keyEvent('recording', 'R', field)).toBeNull();
		expect(keyEvent('recording', ' ', field)).toBeNull();
		expect(keyEvent('ready', ' ', field)).toBeNull();
		expect(keyEvent('review', 'Enter', field)).toBeNull();
		expect(keyEvent('review', 'r', field)).toBeNull();
	}
	const editable = document.createElement('div');
	editable.setAttribute('contenteditable', 'true');
	const inner = document.createElement('span');
	editable.append(inner);
	const box = document.createElement('div');
	box.setAttribute('role', 'textbox');
	document.body.append(editable, box);
	for (const t of [editable, inner, box]) {
		expect(keyEvent('recording', 'r', t)).toBeNull();
		expect(keyEvent('ready', ' ', t)).toBeNull();
	}
	// A focused button or link keeps Space and Enter, but R still redoes.
	const button = document.createElement('button');
	const link = document.createElement('a');
	link.href = '/';
	document.body.append(button, link);
	expect(keyEvent('ready', ' ', button)).toBeNull();
	expect(keyEvent('review', 'Enter', link)).toBeNull();
	expect(keyEvent('recording', 'r', button)).toEqual({ type: 'REDO' });
	// contenteditable="false" is not a field.
	const plain = document.createElement('div');
	plain.setAttribute('contenteditable', 'false');
	document.body.append(plain);
	expect(keyEvent('ready', ' ', plain)).toEqual({ type: 'SPEAK' });
});

test('R in recording → REDO, Enter in review → SUBMIT', () => {
	const body = document.body;
	expect(keyEvent('recording', 'r', body)).toEqual({ type: 'REDO' });
	expect(keyEvent('recording', 'R', window)).toEqual({ type: 'REDO' });
	expect(keyEvent('review', 'r', body)).toEqual({ type: 'REDO' });
	expect(keyEvent('short', 'r', body)).toEqual({ type: 'REDO' });
	expect(keyEvent('review', 'Enter', body)).toEqual({ type: 'SUBMIT' });
	expect(keyEvent('ready', ' ', null)).toEqual({ type: 'SPEAK' });
	expect(keyEvent('recording', ' ', body)).toEqual({ type: 'STOP' });
	// Nothing else.
	expect(keyEvent('short', 'Enter', body)).toBeNull();
	expect(keyEvent('ready', 'r', body)).toBeNull();
	expect(keyEvent('prep', ' ', body)).toBeNull();
	expect(keyEvent('uploading', 'Enter', body)).toBeNull();
	expect(keyEvent('review', ' ', body)).toBeNull();
	expect(keyEvent('recording', 'x', body)).toBeNull();
});
