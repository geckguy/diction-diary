# Diction Diary design system

The direction is **the speaker's journal**: a typeset notebook page, with the day's topic set like a journal entry and coaching laid out as margin notes. It was chosen in Task 16 from three directions, three type systems and three dark palettes. The light theme is warm paper and ink. The dark theme is **ink on slate**: a deep neutral with a faint green-grey cast, soft ink, and a hot ember accent.

Everything lives in two places:

- `web/src/lib/design/tokens.css` holds every colour, the type scale, the font stacks, spacing, radius and motion, as CSS custom properties.
- `web/src/lib/ui/` holds the components: Button, Card, Chart, Highlight, Icon, Legend, LevelRing, MarginNote, Segmented, Tag, ThemeToggle and TimerArc.

`web/src/routes/layout.css` imports the tokens and maps them into Tailwind v4 with `@theme inline`. Utilities such as `bg-surface`, `text-ink-2`, `border-line`, `font-serif` and `text-step-1` therefore follow the theme. Screens use only these tokens and components; there are no raw hex values in screen code.

`layout.css` also holds four shared screen classes: `.notice`, a line that needs attention (a failed load or save) with an ember rule on its left; `.teach`, a teaching line that says what a section will show or why it is empty; and `.field-label` and `.field-input`, the label and input or select of a form field (History's filters, Settings). They are global and sit outside any layer, so a screen's own scoped rule still wins where it differs. They set no margins; each screen keeps its own. Because they are global, a screen or component must not reuse these names for anything else; a scoped rule may only add to them, as Feedback's notice blocks add a grid and a bottom margin. Chart's empty state takes its colour and measure from the global `.teach`, so it relies on `layout.css` being loaded, as it always is inside the app.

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

Two faces, both serifs. Everything that is not display type, the UI included, is set in Newsreader.

| Face        | Weights and styles                                                       | Stack                                                                                | Licence                                                              |
| ----------- | ------------------------------------------------------------------------ | ------------------------------------------------------------------------------------ | -------------------------------------------------------------------- |
| Young Serif | 400                                                                      | `--face-display`: 'Young Serif', Cooper, Georgia, serif                              | SIL OFL 1.1, © 2023 The Young Serif Project Authors                  |
| Newsreader  | variable (opsz and wght); 400 and 600 only; roman, and italic for quotes | `--face-serif`: 'Newsreader Variable', Newsreader, 'Iowan Old Style', Georgia, serif | SIL OFL 1.1, © 2020 The Newsreader Project Authors (Production Type) |

### Roles

| Role                                                                                                       | Face                                                              |
| ---------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| Display: the topic on every screen (Today, Record, Feedback), the wordmark, page titles, Feedback headings | Young Serif 400                                                   |
| Big numbers: the record and prep clocks, the countdown, the take length, the streak, the stats             | Young Serif 400, `font-variant-numeric: tabular-nums lining-nums` |
| Item titles and margin-note titles                                                                         | Newsreader 600, roman                                             |
| Body, UI and labels: nav, buttons, tags, legends, leads, the toggle, kbd, hints                            | Newsreader 400 or 600                                             |
| Small numbers: session times, "best 10", rubric scores, Entry N, timer mark labels                         | Newsreader, at the size of the text beside them                   |
| The speaker's own words: `.said` quotes                                                                    | Newsreader 400 italic                                             |

- **Two families only.** Familjen Grotesk and IBM Plex Mono were dropped in Task 9b, along with the `--face-sans` and `--face-mono` tokens. Tailwind's own `font-sans` and `font-mono` are removed too, and its preflight defaults (`html`, and `code`, `kbd`, `samp`, `pre`) point at `--face-serif`, so nothing falls back to a system face.
- **Weights.** Newsreader uses 400 and 600 only. Buttons (quiet ones included), tags, legend labels, leads and item titles are 600. The toggle, kbd and timer mark labels are 400.
- **Italic** is for the speaker's own words only. Leads, the Today meta line, the Feedback gist and margin-note titles are roman.
- **Young Serif size rule.** Young Serif is used only at 21px or larger. The smallest uses are the wordmark, the Record topic and the stats, at `--step-1`, which renders at 21.25px (see the scale below).
- **Glyphs no face has.** Neither face has ✓ or →. The `Icon` component (`name: 'check' | 'arrow'`) draws them as inline SVG in `currentColor`, sized in `em` and `aria-hidden`. Tag, HealthPanel, the processing stages and the Feedback arrows use it.
- **Self-hosted fonts.** The fonts come from the `@fontsource` npm packages, pinned in `pnpm-lock.yaml`, and are imported in `web/src/routes/+layout.svelte`. Vite bundles the woff2 files into the build, so nothing loads from a font CDN at runtime.
- **What's bundled.** Young Serif uses only its latin subset at 400. Newsreader ships its latin, latin-ext and vietnamese files, roman and italic, but browsers fetch only the subsets a page uses, through `unicode-range`.

### Scale

The root is `html { font: var(--step-0) }`, so **1rem renders at 17px**, not 16px: every rem token is 6.25% larger than its rem value at a 16px root. The sizes below are what renders. The root was left at 17px on purpose, because the screens were approved at these sizes. Media queries still resolve rem against the browser's 16px.

| Token       | Value                           | Renders      | Use                                                              |
| ----------- | ------------------------------- | ------------ | ---------------------------------------------------------------- |
| `--step--2` | 0.8125rem                       | 13.8px       | chart labels, small figures such as pause lengths                |
| `--step--1` | 0.875rem                        | 14.9px       | captions, leads, legends, tags, kbd                              |
| `--step-0`  | 1.0625rem                       | 17px         | UI body; also the root size                                      |
| `--step-1`  | 1.25rem                         | 21.25px      | reading text, item titles, the wordmark, the Record topic, stats |
| `--step-2`  | 1.375rem                        | 23.4px       | margin-note titles, Feedback headings                            |
| `--step-3`  | clamp(1.375rem, 3.4vw, 1.75rem) | 23.4–29.75px | the gist, the streak, the Feedback topic                         |
| `--step-4`  | clamp(2rem, 9vw, 2.75rem)       | 34–46.75px   | the record and prep clocks                                       |
| `--step-5`  | clamp(2rem, 5.8vw, 4rem)        | 34–68px      | the day's topic, the countdown                                   |

The TimerArc mark labels are a fixed 13px inside the SVG, which scales with the arc.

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

- `primary` is the ember button, kept for recording actions (Start speaking, Stop, Submit).
- `secondary` is the everyday button.
- `quiet` reads as an underlined link (Skip this topic, Redo).

```svelte
<Button variant="primary" recording onclick={start}>Start speaking</Button>
<Button variant="quiet" onclick={skip}>Skip this topic</Button>
```

### Card

`as?: 'div' | 'section' | 'article' | 'aside'`, `label?: string` (the accessible name), `children: Snippet`.

Card is a `--surface` sheet with a `--line` border and `--r-md` radius. Use it sparingly: the page itself is the default container.

```svelte
<Card as="section" label="Rubric">…</Card>
```

### Chart

`label: string` (the accessible name), `render: (o: { width: number; colors: Record<string, string> }) => SVGElement | HTMLElement`, `empty?: string`.

Chart draws whatever the caller's `render` returns (Observable Plot on Stats) inside a box with `role="img"`, named by `label`. Plot itself stays out of the component. `render` gets the box's width, or 640 before the box has been measured, and the current theme's colours as resolved values keyed by token name without the `--` (`ink`, `accent`, `k-filler` and the rest of `CHART_TOKENS`), because SVG presentation attributes cannot use `var()`. Chart draws again when the box is resized, when `data-theme` changes and when the system colour scheme changes. With `empty` it shows that line of text instead of a chart.

```svelte
<Chart label="Fillers per minute, by day" render={drawFillers} />
<Chart label="Fillers per minute, by day" render={drawFillers} empty="No sessions yet." />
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

A list named "What the marks mean". Each item shows a sample word marked by Highlight (with `announce={false}`), the kind's label and `kindInfo.meaning`, plus the line style (`kindInfo.line`) for screen readers. Entries sit one per row on three shared columns (sample, label, meaning), so a long meaning wraps inside its column beside its label. Show it on every screen with highlights; pass `kinds` to list only the kinds on the page.

```svelte
<Legend />
<Legend kinds={['filler', 'hedge']} />
```

### LevelRing

`level: number` (0–1), `live?: boolean` (default true; false is the quiet idle ring), `size?: string` (default `'14rem'`).

Its root class is `level-ring`, not `ring`: Tailwind reads a bare `ring` class as its ring utility and draws a 1px box around the element. LevelRing is a breathing ring with `role="meter"`, named "Microphone level", and `aria-valuenow` from 0 to 100. Under reduced motion it holds a fixed size and shows the level as one of five fixed shades (0, ¼, ½, ¾ and full).

```svelte
<LevelRing level={mic.level} />
```

### MarginNote

`lead: string`, `title?: string`, `children?: Snippet`. The lead is small Newsreader 600, the title is larger Newsreader 600, both roman, and the body is UI text.

<!-- prettier-ignore -->
```svelte
<MarginNote lead="Yesterday’s focus" title="Land the first sentence">Open with your claim.</MarginNote>
```

### Segmented

`label: string` (the group's accessible name), `options: { value: T; label: string }[]`, `value: T` (the chosen option), `onchange: (v: T) => void`. `T` is a string type.

A pill of buttons in a `role="group"` named by `label`, one `aria-pressed` button per option, with the chosen one raised. They are plain buttons: Tab moves between them and Enter or Space chooses. A click calls `onchange` with that option's value, even when it is already chosen, so the caller decides whether anything changes. The ThemeToggle and the Stats range switch use it. A screen can set `--seg-pad-x` (default `--space-3`) and `--seg-min-h` (default `auto`) on an ancestor to widen or heighten the buttons; Stats uses `--space-4` and `2.25rem`.

```svelte
<Segmented label="Range" options={RANGES} value={range} onchange={choose} />
```

### Tag

`tone?: 'neutral' | 'ok' | 'fail'`, `children: Snippet`. A small pill. `ok` adds a check (an `Icon`, so the tag's text is only its label) and `fail` adds !, so tone is never shown by colour alone.

```svelte
<Tag tone="fail">Needs a fix</Tag>
```

### ThemeToggle

No props. The module script exports `THEME_KEY` (`'dd-theme'`), the storage key. A Light / Dark / System Segmented control. It sets or removes `data-theme` on `<html>` and saves the choice. Storage failures are caught, and the toggle still works for the page.

```svelte
<ThemeToggle />
```

### TimerArc

`elapsed: number` (seconds), `target?: number` (default 120), `max?: number` (default 180; a full circle), `marks?: number[]` (default `[60, 120]`), `label?: string`, `children?: Snippet` (drawn in the centre, for example a LevelRing).

TimerArc uses `role="progressbar"`, with `aria-valuenow` set to whole seconds and an `aria-valuetext` such as "1:15 of a 2:00 target". The clock, in Young Serif tabular figures, sits in the centre.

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
