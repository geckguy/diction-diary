import { defineConfig } from '@playwright/test';

// One daily session through the real built app, against `diction-diary serve
// --dev-fakes` (e2e/global-setup.ts). Global setup picks the port and writes the
// fake microphone's WAV, then hands both over in the environment: this file is
// evaluated again in each worker, after global setup has set them.
const baseURL = process.env.DD_E2E_URL;
const wav = process.env.DD_E2E_WAV;

export default defineConfig({
	testDir: 'e2e',
	globalSetup: './e2e/global-setup.ts',
	// The test writes a session; a retry or a second worker would write another.
	fullyParallel: false,
	workers: 1,
	retries: 0,
	reporter: 'list',
	use: {
		baseURL,
		channel: 'chrome',
		launchOptions: {
			args: [
				'--use-fake-ui-for-media-stream',
				'--use-fake-device-for-media-stream',
				...(wav ? [`--use-file-for-fake-audio-capture=${wav}`] : [])
			]
		}
	}
});
