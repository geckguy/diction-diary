/**
 * The Origin that the `make dev` proxy sends on to the backend.
 *
 * The backend refuses writes whose Origin is not its own (the cross-site-post
 * guard). A request from the Vite page itself carries the Vite origin, so that
 * one, and only that one, is presented as the backend's. Any other Origin (another
 * site, another port, `null`) passes through unchanged, so the backend still
 * answers `bad_origin`. The hosts are fixed rather than read from the request's
 * Host header, which a DNS-rebinding page controls.
 */
export function proxyOrigin(
	origin: string | undefined,
	vitePort: number | undefined,
	backend: string
): string | undefined {
	if (origin === undefined || vitePort === undefined) return origin;
	const own = [
		`http://localhost:${vitePort}`,
		`http://127.0.0.1:${vitePort}`,
		`http://[::1]:${vitePort}`
	];
	return own.includes(origin) ? backend : origin;
}
