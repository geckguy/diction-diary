# Diction Diary design system

The direction is **the speaker's journal**: a typeset notebook page, with the day's topic set like a journal entry and coaching laid out as margin notes. It was chosen in Task 16 from three directions, three type systems and three dark palettes. The light theme is warm paper and ink. The dark theme is **ink on slate**: a deep neutral with a faint green-grey cast, soft ink, and a hot ember accent.

Everything lives in two places:

- `web/src/lib/design/tokens.css` holds every colour, the type scale, the font stacks, spacing, radius and motion, as CSS custom properties.
- `web/src/lib/ui/` holds the components: Button, Card, Highlight, Legend, LevelRing, MarginNote, Tag, ThemeToggle and TimerArc.

`web/src/routes/layout.css` imports the tokens and maps them into Tailwind v4 with `@theme inline`. Utilities such as `bg-surface`, `text-ink-2`, `border-line`, `font-serif` and `text-step-1` therefore follow the theme. Screens use only these tokens and components; there are no raw hex values in screen code.

## Theme

- **System by default.** Dark follows `prefers-color-scheme`.
- **Override.** `<html data-theme="light">` or `<html data-theme="dark">` takes precedence over the system setting. "System" removes the attribute.
- **Saving the choice.** ThemeToggle saves the choice in `localStorage` under `THEME_KEY` (`dd-theme`, exported from its module script), with every storage call in try/catch. A small inline script in `app.html` applies it before first paint. That script runs before any module loads, so it repeats the key as a literal, and `ThemeToggle.test.ts` fails if the two differ.
- **One place to change dark.** The dark values appear twice in `tokens.css`: once in the system media query, guarded by `:root:not([data-theme='light'])`, and once under `:root[data-theme='dark']`. `tokens.test.ts` fails if the two blocks differ, or if a light token has no dark value.

## Palette

| Token            | Light     | Dark      | Use                                              |
| ---------------- | --------- | --------- | ------------------------------------------------ |
| `--bg`           | `#f7f3ea` | `#161a18` | page background                                  |
| `--surface`      | `#fffdf8` | `#1d2220` | cards, sheets                                    |
| `--raised`       | `#ffffff` | `#252b28` | pressed toggle, popovers                         |
| `--line`         | `#dcd3c2` | `#323a36` | hairline rules                                   |
| `--border`       | `#c9bfab` | `#48524d` | control borders                                  |
| `--ink`          | `#1e1b16` | `#e4e9e4` | body text                                        |
| `--ink-2`        | `#5e574b` | `#b4bcb5` | secondary text                                   |
| `--ink-3`        | `#6b6355` | `#97a199` | muted text, captions                             |
| `--accent`       | `#c0361a` | `#ff6a3d` | ember: recording state, key highlights, failures |
| `--accent-hover` | `#a42d14` | `#ff8560` | hover on accent                                  |
| `--on-accent`    | `#ffffff` | `#1a0802` | text on accent                                   |
| `--ok`           | `#3d6b2f` | `#a9d47a` | passing status                                   |
| `--k-filler`     | `#9a6200` | `#f0b44c` | filler underline                                 |
| `--k-hedge`      | `#3b5b8c` | `#90b7e6` | hedge underline                                  |
| `--k-repetition` | `#8a3a6d` | `#e494c6` | repetition underline                             |
| `--k-restart`    | `#4c6a27` | `#cfd36e` | restart underline                                |
| `--k-overused`   | `#1c6c75` | `#62d0d6` | overused underline                               |
| `--k-starter`    | `#6b4f8f` | `#c4a8e6` | starter overline                                 |
| `--k-other`      | `#6b6355` | `#97a199` | other over- and underline                        |

The accent (ember) is for recording state, the record and submit actions, failures, and a few key highlights. It is not for decoration. Status is never shown by colour alone: Tag adds ✓ or !, and failing health checks also carry the text "Needs a fix".

## Contrast

These ratios are computed from `tokens.css` by `web/src/lib/design/tokens.test.ts`, which runs in `make test`, so this table stays true. The test computes ratios against the solid background colours; translucent fills built with `color-mix` aren't covered.

- **Body text** needs 7:1 (WCAG AAA) on every surface step.
- **Secondary and muted text, the accent, `ok` and every finding-kind underline** need 4.5:1, which is stricter than the 3:1 WCAG asks of non-text marks.

| Foreground on background      | Light | Dark  | Needs |
| ----------------------------- | ----- | ----- | ----- |
| `ink` on `bg`                 | 15.50 | 14.29 | 7:1   |
| `ink-2` on `bg`               | 6.45  | 9.04  | 4.5:1 |
| `ink-3` on `bg`               | 5.36  | 6.59  | 4.5:1 |
| `ink` on `surface`            | 16.88 | 13.12 | 7:1   |
| `ink-2` on `surface`          | 7.02  | 8.30  | 4.5:1 |
| `ink-3` on `surface`          | 5.83  | 6.05  | 4.5:1 |
| `ink` on `raised`             | 17.16 | 11.74 | 7:1   |
| `ink-2` on `raised`           | 7.14  | 7.42  | 4.5:1 |
| `ink-3` on `raised`           | 5.93  | 5.41  | 4.5:1 |
| `accent` on `bg`              | 5.01  | 6.18  | 4.5:1 |
| `ok` on `bg`                  | 5.67  | 10.36 | 4.5:1 |
| `k-filler` on `bg`            | 4.60  | 9.49  | 4.5:1 |
| `k-hedge` on `bg`             | 6.19  | 8.45  | 4.5:1 |
| `k-repetition` on `bg`        | 6.52  | 7.82  | 4.5:1 |
| `k-restart` on `bg`           | 5.58  | 11.04 | 4.5:1 |
| `k-overused` on `bg`          | 5.49  | 9.63  | 4.5:1 |
| `k-starter` on `bg`           | 6.04  | 8.44  | 4.5:1 |
| `k-other` on `bg`             | 5.36  | 6.59  | 4.5:1 |
| `accent` on `surface`         | 5.46  | 5.67  | 4.5:1 |
| `ok` on `surface`             | 6.18  | 9.51  | 4.5:1 |
| `k-filler` on `surface`       | 5.01  | 8.71  | 4.5:1 |
| `k-hedge` on `surface`        | 6.75  | 7.76  | 4.5:1 |
| `k-repetition` on `surface`   | 7.11  | 7.18  | 4.5:1 |
| `k-restart` on `surface`      | 6.08  | 10.14 | 4.5:1 |
| `k-overused` on `surface`     | 5.99  | 8.84  | 4.5:1 |
| `k-starter` on `surface`      | 6.58  | 7.75  | 4.5:1 |
| `k-other` on `surface`        | 5.83  | 6.05  | 4.5:1 |
| `on-accent` on `accent`       | 5.55  | 6.84  | 4.5:1 |
| `on-accent` on `accent-hover` | 7.09  | 8.13  | 4.5:1 |

## Type

| Role                                                                  | Face                                                   | Stack                                                                                               | Licence                                                              |
| --------------------------------------------------------------------- | ------------------------------------------------------ | --------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| Display (the day's topic, page titles)                                | Young Serif 400                                        | `--face-display`: 'Young Serif', Cooper, Georgia, serif                                             | SIL OFL 1.1, © 2023 The Young Serif Project Authors                  |
| Reading (transcripts, quotes, margin notes, gist), with a true italic | Newsreader, variable (opsz and wght), roman and italic | `--face-serif`: 'Newsreader Variable', Newsreader, 'Iowan Old Style', Georgia, serif                | SIL OFL 1.1, © 2020 The Newsreader Project Authors (Production Type) |
| UI (controls, labels, body copy)                                      | Familjen Grotesk, variable (wght), roman only          | `--face-sans`: 'Familjen Grotesk Variable', 'Familjen Grotesk', 'Helvetica Neue', Arial, sans-serif | SIL OFL 1.1, © 2021 The Familjen Grotesk Project Authors             |
| Numbers (timer, dates, stats, kbd)                                    | IBM Plex Mono 400 and 500                              | `--face-mono`: 'IBM Plex Mono', ui-monospace, 'SF Mono', Menlo, monospace                           | SIL OFL 1.1, © 2017 IBM Corp.                                        |

- **Self-hosted fonts.** The fonts come from the `@fontsource` npm packages, pinned in `pnpm-lock.yaml`, and are imported in `web/src/routes/+layout.svelte`. Vite bundles the woff2 files into the build, so nothing loads from a font CDN at runtime.
- **What's bundled.** Young Serif and Plex Mono use only their latin subset and the weights listed above. The two variable families ship their latin, latin-ext and vietnamese files, but browsers fetch only the subsets a page uses, through `unicode-range`.
- **Italics.** UI text has no italic. Italic is always the reading face, Newsreader.

### Scale

| Token       | Size                            | Use                                        |
| ----------- | ------------------------------- | ------------------------------------------ |
| `--step--2` | 0.8125rem (13px)                | kbd, chart and timer mark labels           |
| `--step--1` | 0.875rem                        | captions, margin-note leads, legends, tags |
| `--step-0`  | 1.0625rem                       | UI body                                    |
| `--step-1`  | 1.25rem                         | reading text: transcripts, quotes          |
| `--step-2`  | 1.375rem                        | margin-note titles                         |
| `--step-3`  | clamp(1.375rem, 3.4vw, 1.75rem) | the gist                                   |
| `--step-4`  | clamp(2rem, 9vw, 2.75rem)       | the timer                                  |
| `--step-5`  | clamp(2rem, 5.8vw, 4rem)        | the day's topic                            |

Line heights:

- `--leading-tight` 1.1, for display type.
- `--leading-ui` 1.55, for UI text.
- `--leading-read` 1.8, for transcripts. The extra leading leaves room for the underlines.

## Spacing and radius

| Token                            | Value                                  |
| -------------------------------- | -------------------------------------- |
| `--space-1` … `--space-8`        | 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4.5 rem |
| `--measure`                      | 40rem, the main text column            |
| `--margin-col`                   | 16rem, the margin-note column          |
| `--r-sm` / `--r-md` / `--r-pill` | 4px / 8px / 999px                      |

The page layout is a text column of `--measure` plus a margin column of `--margin-col`, divided by a `--line` hairline. Below 760px the margin column drops underneath, with a top rule. Radius follows hierarchy: pills for buttons, tags and the toggle; `--r-md` for cards; `--r-sm` for kbd and small chips.

## Finding kinds

Each kind is told apart by line style as well as colour, so the marks read without colour (WCAG 1.4.1). `starter` and `other` move the line above the words, so they never rely on thickness alone to differ from `overused`. Every screen that shows highlights also shows the Legend, which draws its samples with Highlight itself. In dark, `--k-restart` is a yellow-green distinct from `--ok`, so a restart mark never reads as a passing status; `tokens.test.ts` checks they differ.

| Kind       | Colour token     | Line                          |
| ---------- | ---------------- | ----------------------------- |
| filler     | `--k-filler`     | wavy underline, 1.5px         |
| hedge      | `--k-hedge`      | dotted underline, 3px         |
| repetition | `--k-repetition` | double underline              |
| restart    | `--k-restart`    | dashed underline, 2px         |
| overused   | `--k-overused`   | thick solid underline, 3.5px  |
| starter    | `--k-starter`    | solid overline                |
| other      | `--k-other`      | dotted overline and underline |

## Components

All components use Svelte 5 runes with typed props, and they are exported from `#lib/ui/index.ts`.

### Button

`variant?: 'primary' | 'secondary' | 'quiet'` (default `'secondary'`), `recording?: boolean` (shows the dot), `children: Snippet`, plus any `<button>` attribute (`type` defaults to `"button"`).

With `href?: string` it renders a link styled as a button, which carries every other attribute except `type` and `disabled`. A disabled one stays a real, disabled button, since a link cannot be disabled.

Variants:

- `primary` is the ember button, kept for recording actions (Speak now, Start recording, Stop, Submit).
- `secondary` is the everyday button.
- `quiet` reads as an underlined link (Skip this topic, Redo).

```svelte
<Button variant="primary" recording onclick={start}>Start recording</Button>
<Button variant="quiet" onclick={skip}>Skip this topic</Button>
```

### Card

`as?: 'div' | 'section' | 'article' | 'aside'`, `label?: string` (the accessible name), `children: Snippet`.

Card is a `--surface` sheet with a `--line` border and `--r-md` radius. Use it sparingly: the page itself is the default container.

```svelte
<Card as="section" label="Rubric">…</Card>
```

### Highlight

`kind: FindingKind`, `text?: string` or `children`, `note?: string` (a coach note, read after the kind), `announce?: boolean` (default true).

Highlight renders `<mark class="hl k-{kind}" data-kind={kind}>` and, when `announce` is on, a visually hidden " (kind: note)" so screen readers hear the kind and note once. It sets no `title`, which would read them a second time. A visible hover or focus note belongs to the screen that shows the transcript. Pass `announce={false}` when something else already names the kind, as the Legend does.

```svelte
<Highlight kind="hedge" text="I think" />
<Highlight kind="overused" note="Pick one exact word.">really</Highlight>
```

### Legend

`kinds?: FindingKind[]` (default: every kind, in `KINDS` order).

A list named "What the marks mean". Each item shows a sample word marked by Highlight (with `announce={false}`), the kind's label and `kindInfo.meaning`, plus the line style (`kindInfo.line`) for screen readers. Show it on every screen with highlights; pass `kinds` to list only the kinds on the page.

```svelte
<Legend />
<Legend kinds={['filler', 'hedge']} />
```

### LevelRing

`level: number` (0–1), `live?: boolean` (default true; false is the quiet idle ring), `size?: string` (default `'14rem'`).

LevelRing is a breathing ring with `role="meter"`, named "Microphone level", and `aria-valuenow` from 0 to 100. Under reduced motion it holds a fixed size and shows the level as one of five fixed shades (0, ¼, ½, ¾ and full).

```svelte
<LevelRing level={mic.level} />
```

### MarginNote

`lead: string`, `title?: string`, `children?: Snippet`. The lead is a small italic in the reading face, the title is a larger reading-face italic, and the body is UI text.

<!-- prettier-ignore -->
```svelte
<MarginNote lead="Yesterday’s focus" title="Land the first sentence">Open with your claim.</MarginNote>
```

### Tag

`tone?: 'neutral' | 'ok' | 'fail'`, `children: Snippet`. A small pill. `ok` adds ✓ and `fail` adds !, so tone is never shown by colour alone.

```svelte
<Tag tone="fail">Needs a fix</Tag>
```

### ThemeToggle

No props. The module script exports `THEME_KEY` (`'dd-theme'`), the storage key. A Light / Dark / System group of `aria-pressed` buttons. It sets or removes `data-theme` on `<html>` and saves the choice. Storage failures are caught, and the toggle still works for the page.

```svelte
<ThemeToggle />
```

### TimerArc

`elapsed: number` (seconds), `target?: number` (default 120), `max?: number` (default 180; a full circle), `marks?: number[]` (default `[60, 120]`), `label?: string`, `children?: Snippet` (drawn in the centre, for example a LevelRing).

TimerArc uses `role="progressbar"`, with `aria-valuenow` set to whole seconds and an `aria-valuetext` such as "1:15 of a 2:00 target". The mono clock sits in the centre.

```svelte
<TimerArc elapsed={seconds} target={config.target_seconds} max={config.max_seconds}>
	<LevelRing level={mic.level} size="9rem" />
</TimerArc>
```

## Motion

- **Purposeful and subtle.** Motion is for stage transitions, the recording pulse, the level ring and the timer arc. Nothing animates for decoration, and there are no entrance animations on sections.
- **Duration tokens:**
  - `--dur-1` 120ms, for hovers and presses.
  - `--dur-2` 240ms, for state changes and the timer arc.
  - `--dur-pulse` 1600ms, for the recording pulse.
  - `--ease-out`, the easing curve.
- **`prefers-reduced-motion: reduce`:**
  - every `--dur-*` token drops to 0ms, so CSS transitions stop;
  - the pulse is turned off;
  - components that animate from script check `matchMedia` through `reducedMotion()` in `#lib/ui/motion.svelte.ts`. LevelRing holds its size and uses stepped shades, and TimerArc advances without easing.
- **Recording feedback.** A live recording must always be obvious without motion, through the ember colour and the "Recording" text.
