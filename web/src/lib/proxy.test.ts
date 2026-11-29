import { expect, test } from 'vitest';
import { proxyOrigin } from '#lib/proxy.ts';

const BACKEND = 'http://127.0.0.1:8765';

test('only the Vite page’s own origin is rewritten; any other passes through', () => {
	expect(proxyOrigin('http://localhost:5173', 5173, BACKEND)).toBe(BACKEND);
	expect(proxyOrigin('http://127.0.0.1:5173', 5173, BACKEND)).toBe(BACKEND);
	for (const foreign of ['https://evil.example', 'http://localhost:5174', 'null']) {
		expect(proxyOrigin(foreign, 5173, BACKEND)).toBe(foreign);
	}
	expect(proxyOrigin(undefined, 5173, BACKEND)).toBeUndefined();
});

test('the Vite page reached over IPv6 loopback is rewritten too', () => {
	expect(proxyOrigin('http://[::1]:5173', 5173, BACKEND)).toBe(BACKEND);
});
