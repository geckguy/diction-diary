// Builds the app, then serves it from `diction-diary serve --dev-fakes` with a
// scratch data_dir in a temp dir (never ./data). Returns the teardown.
import { execFileSync, spawn, type ChildProcess } from 'node:child_process';
import {
	copyFileSync,
	existsSync,
	mkdirSync,
	mkdtempSync,
	openSync,
	rmSync,
	writeFileSync
} from 'node:fs';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';

const ROOT = resolve(import.meta.dirname, '..', '..');
const HEALTH_TIMEOUT_MS = 60_000;
const KILL_GRACE_MS = 3_000;
// Where a failed setup leaves the server's log, since the temp dir goes.
const KEPT_LOG = join(ROOT, 'web', 'test-results', 'server.log');

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** A port nothing is listening on right now. */
function freePort(): Promise<number> {
	return new Promise((ok, fail) => {
		const srv = createServer();
		srv.once('error', fail);
		srv.listen(0, '127.0.0.1', () => {
			const addr = srv.address();
			srv.close(() =>
				addr && typeof addr === 'object' ? ok(addr.port) : fail(new Error('no port'))
			);
		});
	});
}

/** True while any process in the group led by `pid` is alive. */
function groupAlive(pid: number): boolean {
	try {
		process.kill(-pid, 0);
		return true;
	} catch {
		return false;
	}
}

/** SIGINT to the server's process group; SIGKILL if it is still there after a grace. */
async function stopGroup(pid: number): Promise<void> {
	if (!groupAlive(pid)) return;
	try {
		process.kill(-pid, 'SIGINT');
	} catch {
		return;
	}
	const until = Date.now() + KILL_GRACE_MS;
	while (Date.now() < until && groupAlive(pid)) await sleep(100);
	if (groupAlive(pid)) {
		try {
			process.kill(-pid, 'SIGKILL');
		} catch {
			// gone between the check and the kill
		}
		// Bounded too: a group that outlives SIGKILL is left behind, not waited on.
		const killUntil = Date.now() + KILL_GRACE_MS;
		while (Date.now() < killUntil && groupAlive(pid)) await sleep(50);
	}
}

/** Polls /api/health until it answers, failing early if the server exits. */
async function waitForHealth(url: string, child: ChildProcess): Promise<void> {
	const until = Date.now() + HEALTH_TIMEOUT_MS;
	while (Date.now() < until) {
		if (child.exitCode !== null || child.signalCode !== null) {
			throw new Error(`diction-diary exited before /api/health answered; see ${KEPT_LOG}`);
		}
		try {
			const res = await fetch(`${url}/api/health`);
			if (res.ok) return;
		} catch {
			// not listening yet
		}
		await sleep(250);
	}
	throw new Error(`/api/health did not answer within ${HEALTH_TIMEOUT_MS} ms; see ${KEPT_LOG}`);
}

export default async function globalSetup() {
	execFileSync('make', ['build'], { cwd: ROOT, stdio: 'inherit' });

	const dir = mkdtempSync(join(tmpdir(), 'dd-e2e-'));
	let child: ChildProcess | null = null;
	const log = join(dir, 'server.log');
	const teardown = async (keepLog = false) => {
		if (child?.pid !== undefined) await stopGroup(child.pid);
		try {
			if (keepLog && existsSync(log)) {
				mkdirSync(dirname(KEPT_LOG), { recursive: true });
				copyFileSync(log, KEPT_LOG);
			}
		} catch {
			// Best effort: a failed copy must not mask the setup error the caller rethrows.
		} finally {
			rmSync(dir, { recursive: true, force: true });
		}
	};

	try {
		const port = await freePort();
		const config = join(dir, 'config.toml');
		writeFileSync(
			config,
			[
				'host = "127.0.0.1"',
				`port = ${port}`,
				`data_dir = ${JSON.stringify(join(dir, 'data'))}`,
				`web_dir = ${JSON.stringify(join(ROOT, 'web', 'build'))}`,
				''
			].join('\n')
		);

		// About 8 s of speech, resampled to 48 kHz for Chrome's fake microphone.
		const aiff = join(dir, 'speech.aiff');
		const wav = join(dir, 'speech.wav');
		execFileSync('say', [
			'-o',
			aiff,
			'So I think the best trip I ever took was to the mountains. It was really quiet up there, and we walked for hours every day.'
		]);
		execFileSync('ffmpeg', [
			'-v',
			'error',
			'-y',
			'-i',
			aiff,
			'-ar',
			'48000',
			'-ac',
			'1',
			'-c:a',
			'pcm_s16le',
			'-af',
			'apad',
			'-t',
			'8',
			wav
		]);

		const out = openSync(log, 'a');
		// Its own process group, so the teardown reaches uv and the server under it.
		child = spawn('uv', ['run', 'diction-diary', 'serve', '--dev-fakes', '--config', config], {
			cwd: ROOT,
			detached: true,
			stdio: ['ignore', out, out]
		});

		const url = `http://127.0.0.1:${port}`;
		await waitForHealth(url, child);

		process.env.DD_E2E_URL = url;
		process.env.DD_E2E_WAV = wav;
	} catch (e) {
		await teardown(true);
		throw e;
	}
	return () => teardown();
}
