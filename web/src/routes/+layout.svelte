<script lang="ts">
	import './layout.css';
	// Self-hosted fonts (OFL), bundled by Vite; nothing loads from a font CDN.
	// Two faces: Young Serif imports only its latin subset at 400. Newsreader is
	// variable and imports every subset it ships, and browsers fetch only the
	// files a page needs, through unicode-range. Its italic is for quotes.
	import '@fontsource/young-serif/latin-400.css';
	import '@fontsource-variable/newsreader/opsz.css';
	import '@fontsource-variable/newsreader/opsz-italic.css';
	import { page } from '$app/state';
	import favicon from '#lib/assets/favicon.svg';
	import ThemeToggle from '#lib/ui/ThemeToggle.svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();

	const links = [
		{ href: '/', label: 'Today' },
		{ href: '/history', label: 'History' },
		{ href: '/stats', label: 'Stats' },
		{ href: '/notebook', label: 'Notebook' },
		{ href: '/settings', label: 'Settings' }
	];

	const path = $derived(page.url.pathname);
	// The record screen is focus mode: no header.
	const focus = $derived(path === '/record' || path.startsWith('/record/'));

	const under = (p: string) => path === p || path.startsWith(`${p}/`);

	function current(href: string): boolean {
		if (href === '/') return path === '/';
		// A session is an entry in History.
		if (href === '/history' && under('/sessions')) return true;
		return under(href);
	}
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
</svelte:head>

{#if !focus}
	<header
		class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-8 gap-y-3 border-b border-line px-4 py-4 sm:px-8 lg:px-16"
	>
		<p class="m-0 font-display text-step-1">Diction Diary</p>
		<!-- From sm up the links hold one row. Where wordmark, links and toggle don't
		     all fit (about 640–820px) the toggle wraps under them instead. -->
		<nav aria-label="Main" class="w-full sm:w-auto sm:flex-1">
			<ul class="m-0 flex list-none flex-wrap gap-x-5 gap-y-1 p-0 sm:flex-nowrap">
				{#each links as link (link.href)}
					<li>
						<a
							href={link.href}
							aria-current={current(link.href) ? 'page' : undefined}
							class="nav-link">{link.label}</a
						>
					</li>
				{/each}
			</ul>
		</nav>
		<!-- After the nav, in reading order and on screen: at phone width it takes the
		     last row rather than pushing the nav down. -->
		<ThemeToggle />
	</header>
{/if}

{@render children()}

<style>
	.nav-link {
		display: inline-block;
		padding: var(--space-1) 0;
		color: var(--ink-2);
		text-decoration: none;
		border-bottom: 2px solid transparent;
		transition: border-color var(--dur-1) var(--ease-out);
	}
	.nav-link:hover {
		color: var(--ink);
	}
	.nav-link[aria-current='page'] {
		color: var(--ink);
		border-bottom-color: var(--ink);
	}
</style>
