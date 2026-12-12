# Design: Maloja

The locked system. Every Hallmark run reads this first and pages share it. Change it on purpose; the file is the rule.

The decisions behind it, the rules for building something new, the wiring scripts rely on, and the dev tools for UI work are in [`dev/ui/README.md`](dev/ui/README.md). Restyling one instance with custom CSS is covered in [`CUSTOM_CSS.md`](CUSTOM_CSS.md).

## System
- Genre: editorial
- Shape of the first page: app screen; the home page is the diary of the last days (the `startpage_days` setting, 7 by default) with the chart in the margin
- Theme: custom (vibe: "a trade chart sheet with a contact strip for every day")
- Idea: your listening kept as a diary of covers and published as a chart: the days lead, the chart sheet sums them up
- Axes: light/display-condensed/chromatic-magenta · posture: restrained, plus honour tokens · modes: light and dark, following the system

## Tokens
`maloja/web/static/css/tokens.css` is the source of truth. Every block is wrapped in `:where()`, so custom CSS from `/static_custom/css` (loaded last) overrides any token with a plain `:root { … }`. Colours hold both modes in `light-dark()`; dark is re-derived, never inverted. The roles (light values):
```css
:root {
  --color-paper: oklch(97.2% 0.006 250);  --color-paper-2: oklch(94.4% 0.008 250);  --color-paper-3: oklch(91% 0.01 250);
  --color-ink: oklch(19% 0.02 262);  --color-ink-2: oklch(34% 0.02 262);  --color-muted: oklch(47% 0.018 260);  --color-rule: oklch(86% 0.01 255);
  --color-accent: oklch(55% 0.23 332);  --color-accent-ink: oklch(98.5% 0.005 332);  --color-focus: oklch(53% 0.22 332);
  --color-gold / -platinum / -diamond / -silver / -bronze: honours only (certifications and medals)
  --font-display / --font-body: "Martian Grotesk";  --font-mono: "Martian Mono";
  --wdth-display: 75;  --wdth-head: 150;  --wdth-body: 100;  --weight-body: 400;  --weight-strong: 600;  --weight-display: 850;
  --radius-chip: 999px;  --radius-art: 2px;  --radius-card: 6px;  --rule: 1px;  --rule-heavy: 3px;  --shadow-card: none;
}
```
The spacing, type scale, easings and durations live there too.

## Faces: four voices, one family and its mono
- **Display**, compressed (`--wdth-display`) and heavy: ranks, the No. 1 numeral, day numbers, page titles, entity names.
- **Head**, expanded (`--wdth-head`): section heads, the Tracks / Artists / Albums tabs, the wordmark. Keep these heads short; the wide cut runs long.
- **Body**, normal width: everything read, tables, controls.
- **Mono**: play counts, times, stats. Mono never sets labels or table heads.
- The repo bundles Martian Grotesk and Martian Mono (OFL), self-hosted, no outside requests. A licensed face is never committed: an instance puts its files in the data directory's `custom_css/` folder, adds its own `@font-face`, and overrides the font and width tokens (the owner's instance runs GT Flexa: `--wdth-display: 40; --wdth-head: 160`, GT Flexa Mono for figures). Each voice asks for its width with `font-stretch` (the `--wdth-*` token as a percentage), so a variable font's width axis follows it, and a family of static widths declares each file with its own `font-stretch` under one family name.
- Martian Grotesk's digits are proportional, so figures that compare go in the mono. Korean and Japanese fall back to system faces.

## Objects
- Logo: a ridge of two summits, the later one higher, in the accent, standing on the ink rule: the plays-per-month chart in small, and an M. Solid below 48px; at home-screen sizes a line over a tint, as the chart is drawn. Fixed, the same on every install. The masthead uses the wordmark alone.
- Masthead: wordmark, four sections (Home, Charts, Scrobbles, Wrapped), search, Admin, over a 3px ink rule. The footer is a rule and a few links.
- The day strip: the date in compressed numerals, the covers played in order, each frame noted underneath as on a contact sheet (the time, the title in two lines at most, then the artist where the page doesn't already name it), a run of plays from one cover merged into one larger frame (×2, ×5), capped at 24 frames with a link to the rest; a missing cover is its title set in the compressed face, a thumbnail its first letter. "Most played" shows only when something was played twice.
- The No. 1 lockup: a giant compressed numeral in the accent, the cover, the title, then plays, last chart, weeks at No. 1 and certification as a fact row.
- The ranking: a real table, rank in compressed numerals, movement as glyph plus number plus hidden text (never colour alone), a heavier rule every fifth row.
- Honours: medals as pills in gold, silver and bronze; certifications as a disc and a word. The honour colours mean nothing else.
- Plays over time: one line in the accent over a tinted fill, zero baseline, hairline grid, the top three peaks named after what was played most; on a phone the names become a numbered list.

## Controls
- Primary: ink fill, paper text, pill radius, 32 to 40px tall, 44px hit area on phones.
- Secondary: 1px rule outline, same radius and height. Range and chart switches are links with `aria-current`, the state in the URL.
- Current nav item: a 3px accent bar under it. Focus: a 2px accent outline, instant.

## Motion
- Character: still. Colour and opacity changes at 120ms on hover; no reveals, no scroll effects; under reduced motion everything ends at once. Wrapped's story is the one exception (below).

## Variants
- **Wrapped** is the yearly celebration and the one page whose colour moves: the accent and a light paper tint take the hue of the year's top cover (`--wrapped-hue` overrides it), at fixed lightness and chroma so contrast holds at every hue. Everything else, the faces and voices, the shell, the rankings and honours, stays the system's. Its story cards may animate, with a reduced-motion end state.

## Exports
`maloja/web/static/css/tokens.css` in this project. Tailwind, DTCG or shadcn blocks are added here on request.
