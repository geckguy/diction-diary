<script lang="ts">
	import './layout.css';
	// Self-hosted fonts (OFL), bundled by Vite; nothing loads from a font CDN.
	// Only the latin subsets and the styles the design uses are imported.
	import '@fontsource/young-serif/latin-400.css';
	import '@fontsource-variable/newsreader/opsz.css';
	import '@fontsource-variable/newsreader/opsz-italic.css';
	import '@fontsource-variable/familjen-grotesk/wght.css';
	import '@fontsource/ibm-plex-mono/latin-400.css';
	import '@fontsource/ibm-plex-mono/latin-500.css';
	import favicon from '#lib/assets/favicon.svg';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
</svelte:head>

{@render children()}
