// Type systems for direction A (Task 16). The palette, layout and components
// stay fixed; only these faces and their tuning change. `a` is the original.
// Every face here is SIL Open Font License and self-hostable.

export interface TypeSystem {
	name: string;
	/** Google Fonts css2 query (the part after `?`, without display=swap). */
	fonts: string;
	vars: Record<string, string>;
}

const G = 'Georgia, serif';

export const typeSystems: Record<'a' | 'a1' | 'a2' | 'a3', TypeSystem> = {
	a: {
		name: 'Direction A: the speaker’s journal',
		fonts:
			'family=Fraunces:ital,opsz,wght@0,9..144,300..700;1,9..144,300..700&family=Source+Sans+3:ital,wght@0,400..700;1,400..700&family=IBM+Plex+Mono:wght@400;500',
		vars: {
			'--display': `'Fraunces', 'Iowan Old Style', ${G}`,
			'--serif': `'Fraunces', 'Iowan Old Style', ${G}`,
			'--sans': "'Source Sans 3', 'Segoe UI', system-ui, sans-serif",
			'--mono': "'IBM Plex Mono', ui-monospace, 'SF Mono', Menlo, monospace",
			'--topic-wght': '360',
			'--topic-size': 'clamp(2.125rem, 6.2vw, 4.25rem)',
			'--topic-lh': '1.06',
			'--topic-track': '-0.018em',
			'--note-wght': '450',
			'--body-size': '1.0625rem',
			'--text-size': '1.1875rem',
			'--text-lh': '1.85'
		}
	},
	a1: {
		name: 'A1: book (Alegreya throughout)',
		fonts: 'family=Alegreya:ital,wght@0,400..900;1,400..900',
		vars: {
			'--display': `'Alegreya', 'Palatino Linotype', ${G}`,
			'--serif': `'Alegreya', 'Palatino Linotype', ${G}`,
			'--sans': `'Alegreya', 'Palatino Linotype', ${G}`,
			// Alegreya's lining tabular figures stand in for a mono.
			'--mono': `'Alegreya', 'Palatino Linotype', ${G}`,
			'--topic-wght': '500',
			'--topic-size': 'clamp(2.25rem, 6.4vw, 4.5rem)',
			'--topic-lh': '1.04',
			'--topic-track': '-0.008em',
			'--note-wght': '500',
			'--body-size': '1.125rem',
			'--text-size': '1.3125rem',
			'--text-lh': '1.75'
		}
	},
	a2: {
		name: 'A2: press (Young Serif, Newsreader, Familjen Grotesk)',
		fonts:
			'family=Young+Serif&family=Newsreader:ital,opsz,wght@0,6..72,300..700;1,6..72,300..700&family=Familjen+Grotesk:ital,wght@0,400..700;1,400..700&family=IBM+Plex+Mono:wght@400;500',
		vars: {
			'--display': `'Young Serif', 'Cooper', ${G}`,
			'--serif': `'Newsreader', 'Iowan Old Style', ${G}`,
			'--sans': "'Familjen Grotesk', 'Helvetica Neue', Arial, sans-serif",
			'--mono': "'IBM Plex Mono', ui-monospace, 'SF Mono', Menlo, monospace",
			'--topic-wght': '400',
			'--topic-size': 'clamp(2rem, 5.8vw, 4rem)',
			'--topic-lh': '1.1',
			'--topic-track': '-0.012em',
			'--note-wght': '500',
			'--body-size': '1.0625rem',
			'--text-size': '1.25rem',
			'--text-lh': '1.8'
		}
	},
	a3: {
		name: 'A3: typed (Courier Prime throughout)',
		fonts: 'family=Courier+Prime:ital,wght@0,400;0,700;1,400;1,700',
		vars: {
			'--display': "'Courier Prime', 'Courier New', ui-monospace, monospace",
			'--serif': "'Courier Prime', 'Courier New', ui-monospace, monospace",
			'--sans': "'Courier Prime', 'Courier New', ui-monospace, monospace",
			'--mono': "'Courier Prime', 'Courier New', ui-monospace, monospace",
			'--topic-wght': '700',
			'--topic-size': 'clamp(1.75rem, 5vw, 3.125rem)',
			'--topic-lh': '1.14',
			'--topic-track': '-0.03em',
			'--note-wght': '400',
			'--body-size': '1rem',
			'--text-size': '1.125rem',
			'--text-lh': '1.85'
		}
	}
};
