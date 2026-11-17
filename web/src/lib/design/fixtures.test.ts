import { describe, expect, test } from 'vitest';
import { findings, review, segments, words } from './fixtures.ts';

describe('design fixtures', () => {
	const text = words.map((w) => w.text).join(' ');

	test('the transcript is about 120 words', () => {
		expect(words.length).toBeGreaterThanOrEqual(110);
		expect(words.length).toBeLessThanOrEqual(140);
	});

	test('issue quotes appear verbatim in the transcript', () => {
		for (const i of review.issues) expect(text).toContain(i.quote);
	});

	test('findings cover at least four kinds, one added by the coach', () => {
		expect(new Set(findings.map((f) => f.kind)).size).toBeGreaterThanOrEqual(4);
		expect(findings.some((f) => f.source === 'llm' && f.verdict === 'added')).toBe(true);
	});

	test('findings do not overlap', () => {
		for (let i = 1; i < findings.length; i++) {
			expect(findings[i].start_idx).toBeGreaterThan(findings[i - 1].end_idx);
		}
	});

	test('segments rebuild the transcript text', () => {
		const rebuilt = segments()
			.map((s) => s.text)
			.join('');
		expect(rebuilt.replace(/\s+/g, ' ').trim()).toBe(text);
		expect(segments().filter((s) => s.finding).length).toBe(findings.length);
	});
});
