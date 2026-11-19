// Dark palette options for direction A with the A2 type (Task 16). Each one
// replaces the --dark-* fallbacks in DirectionA.svelte; the light theme is
// untouched. Read by contrast.test.ts, so keep one `'token': '#hex'` per line.

export interface DarkPalette {
	name: string;
	tokens: Record<string, string>;
}

export const darkPalettes: Record<'d1' | 'd2' | 'd3', DarkPalette> = {
	d1: {
		name: 'lamplit desk',
		tokens: {
			bg: '#1a1612',
			surface: '#221d18',
			raised: '#2b251f',
			line: '#3a322a',
			border: '#504538',
			ink: '#efe6d6',
			'ink-2': '#c2b5a0',
			'ink-3': '#a39682',
			accent: '#ff7a4a',
			'accent-hover': '#ff946c',
			'on-accent': '#1f0d05',
			'k-filler': '#e8b25a',
			'k-hedge': '#a3bbd9',
			'k-repetition': '#e3a0c8',
			'k-restart': '#b5cf86',
			'k-overused': '#7fcfc8'
		}
	},
	d2: {
		name: 'dark paper',
		tokens: {
			bg: '#1f201b',
			surface: '#272822',
			raised: '#30312a',
			line: '#3d3e36',
			border: '#545549',
			ink: '#ece4cd',
			'ink-2': '#c6bea6',
			'ink-3': '#a8a08a',
			accent: '#f47b50',
			'accent-hover': '#ff9470',
			'on-accent': '#1c0c05',
			'k-filler': '#e3b45e',
			'k-hedge': '#a8bedd',
			'k-repetition': '#dca2c8',
			'k-restart': '#bcd18e',
			'k-overused': '#86cfc3'
		}
	},
	d3: {
		name: 'ink on slate',
		tokens: {
			bg: '#161a18',
			surface: '#1d2220',
			raised: '#252b28',
			line: '#323a36',
			border: '#48524d',
			ink: '#e4e9e4',
			'ink-2': '#b4bcb5',
			'ink-3': '#97a199',
			accent: '#ff6a3d',
			'accent-hover': '#ff8560',
			'on-accent': '#1a0802',
			'k-filler': '#f0b44c',
			'k-hedge': '#90b7e6',
			'k-repetition': '#e494c6',
			'k-restart': '#a9d47a',
			'k-overused': '#62d0d6'
		}
	}
};
