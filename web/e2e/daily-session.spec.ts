// One day's practice through the real app: Today → Record → Feedback → History.
// The server runs with --dev-fakes: its transcriber returns a canned transcript
// with fillers and a restart, so the analyser and fake coach always leave marks.
import { expect, test } from '@playwright/test';

test.beforeAll(() => {
	if (!process.env.DD_E2E_URL || !process.env.DD_E2E_WAV) {
		throw new Error('DD_E2E_URL and DD_E2E_WAV are unset: run through make e2e');
	}
});

test('today → record → feedback', async ({ page, request }) => {
	const today = await (await request.get('/api/today')).json();

	await page.goto('/');
	await expect(page.getByRole('heading', { name: today.topic.prompt })).toBeVisible();

	// Today's "Start speaking" opens the recorder, which waits for its own.
	await page.getByRole('link', { name: 'Start speaking' }).click();
	await expect(page).toHaveURL(/\/record$/);
	const speak = page.getByRole('button', { name: 'Start speaking' });
	await expect(speak).toBeEnabled();
	await speak.click();

	await expect(page.locator('.count')).toBeVisible();
	await expect(page.locator('#phase-status')).toHaveText('Recording', { timeout: 10_000 });
	await page.waitForTimeout(3_000);

	await page.getByRole('button', { name: 'Stop' }).click();
	await expect(page.locator('#short-why')).toBeVisible();
	await page.getByRole('button', { name: 'Submit anyway' }).click();

	await expect(page).toHaveURL(/\/sessions\/\d+$/);
	await expect(page.locator('.gist')).toBeVisible({ timeout: 30_000 });
	const transcript = page.getByTestId('transcript');
	expect(await transcript.locator('mark.hl').count()).toBeGreaterThan(0);

	// A plain word that starts inside the ~3 s take: "best", 1.5 s in.
	const audio = page.locator('audio');
	await expect(audio).toBeVisible();
	await transcript.locator('span[data-idx="5"]').click();
	await expect
		.poll(() => audio.evaluate((a: HTMLAudioElement) => a.currentTime))
		.toBeGreaterThan(0);

	await page.goto('/history');
	await expect(page.locator('tbody tr')).toHaveCount(1);

	// One finished session is enough for Stats to draw a real chart.
	await page.goto('/stats');
	await expect(page.locator('[role="img"] svg').first()).toBeVisible();
});
