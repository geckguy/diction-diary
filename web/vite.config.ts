import tailwindcss from '@tailwindcss/vite';
import { svelteTesting } from '@testing-library/svelte/vite';
import { defineConfig } from 'vitest/config';
import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { proxyOrigin } from '#lib/proxy.ts';

// The backend (Robyn) listens here. `serve` has no --port flag: the port comes from
// config.toml. `make dev` (scripts/dev.sh) reads the `port = N` line of the --config
// file it is given, or of ./config.toml, and exports it as DD_PORT; without such a
// line DD_PORT is unset and this falls back to the backend's default, 8765.
const BACKEND = `http://127.0.0.1:${process.env.DD_PORT ?? '8765'}`;

export default defineConfig({
	plugins: [
		tailwindcss(),
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			// A single-page app: every unknown path falls back to index.html, which
			// the backend also serves for paths it does not know.
			adapter: adapter({ fallback: 'index.html' })
		}),
		svelteTesting()
	],
	server: {
		proxy: {
			'/api': {
				target: BACKEND,
				// The backend refuses any Host but its own (the DNS-rebinding guard), so
				// the Host is rewritten. It also refuses any write whose Origin is not
				// its own (the cross-site-post guard): only the Vite page's own origin
				// is presented as the backend's, and any other passes through, so the
				// backend still refuses it. The Vite port is the one the request came
				// in on, since Vite moves to the next port when 5173 is taken.
				changeOrigin: true,
				configure: (proxy) => {
					proxy.on('proxyReq', (proxyReq, req) => {
						const origin = req.headers.origin;
						const sent = proxyOrigin(origin, req.socket.localPort, BACKEND);
						if (sent !== undefined && sent !== origin) proxyReq.setHeader('origin', sent);
					});
				}
			}
		}
	},
	test: {
		expect: { requireAssertions: true },
		environment: 'jsdom',
		include: ['src/**/*.{test,spec}.{js,ts}'],
		setupFiles: ['./vitest-setup.ts']
	}
});
