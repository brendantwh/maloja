# Custom CSS: restyling your Maloja

Maloja has one design, described in [`DESIGN.md`](DESIGN.md). You can restyle your own instance without touching Maloja's files: put CSS files in your `custom_css` folder, and they load after Maloja's own styles.

This guide is for you, and for an AI agent you ask to make a theme. If you're an agent, read [For AI agents](#for-ai-agents) first.

## Where the files go

| Install | Folder |
|---|---|
| Docker / container | `/etc/maloja/custom_css` (inside the container; mount it as a volume to keep it) |
| `MALOJA_DATA_DIRECTORY` set | `<that directory>/custom_css` |
| Otherwise | the `custom_css` folder in Maloja's config directory |

- Every `.css` file in that folder is loaded, on every page, after Maloja's own stylesheets.
- **Keep one file**, e.g. `custom_css/theme.css`. With several files, their order isn't guaranteed.
- Other files in the folder (fonts, images) are served at `/static_custom/css/<path>`, so `custom_css/fonts/My.woff2` is `url("/static_custom/css/fonts/My.woff2")`.

**Seeing your changes:**
- Maloja reads the list of files once, at startup. **After adding or removing a file, restart Maloja.** Editing an existing file needs no restart.
- Browsers keep custom CSS for up to an hour. **Hard-reload** (Shift-reload, or Cmd-Shift-R on a Mac) to see an edit right away.

## Change tokens first

Almost everything on the site is drawn from **design tokens**: CSS custom properties defined in [`maloja/web/static/css/tokens.css`](maloja/web/static/css/tokens.css). Maloja's tokens have no specificity (they sit inside `:where()`), so a plain `:root` block in your file overrides them:

```css
:root {
	--color-accent: oklch(58% 0.17 250);   /* a blue signal instead of magenta */
}
```

Prefer tokens over styling selectors. A token change reaches every page at once, survives Maloja upgrades that change markup, and keeps the pages consistent with each other.

### Light and dark

Maloja follows the device's light or dark setting. Its colour tokens hold both values in `light-dark(light, dark)`.

- **A single value applies to both modes.** `--color-accent: red` is red in light and in dark.
- **To set each mode**, use `light-dark()` yourself:
  ```css
  :root { --color-accent: light-dark(oklch(52% 0.17 250), oklch(70% 0.14 250)); }
  ```
- **To force one mode** whatever the device says, set the colour scheme:
  ```css
  :root { color-scheme: dark; }
  ```

### The tokens worth knowing

**Colour.** Values are `oklch(lightness chroma hue)`. Keep lightness similar to the original when you change a hue, and the contrast stays about the same.

| Token | What it colours |
|---|---|
| `--color-paper`, `--color-paper-2`, `--color-paper-3` | The page background, then raised and hovered surfaces, then empty cover frames and chart fills |
| `--color-ink`, `--color-ink-2`, `--color-muted` | Text from strongest to quietest; `--color-ink` also draws the heavy rules |
| `--color-rule` | Hairlines between rows and blocks |
| `--color-accent` | The one signal colour: the No. 1 numeral, the current nav item, chart lines, focus |
| `--color-accent-ink` | Text placed on top of the accent |
| `--color-focus` | Keyboard focus outlines |
| `--color-bar` | Bars on the Pulse page, and the scrollbar |
| `--color-error`, `--color-success` | Messages and admin states |
| `--color-gold`, `--color-platinum`, `--color-diamond`, `--color-silver`, `--color-bronze` (and their `-edge` tokens) | Certifications and medals only |

**Type.**

| Token | What it sets |
|---|---|
| `--font-display` | The compressed, heavy voice: ranks, the No. 1 numeral, dates, titles, names. Set wide, it's also the "head" voice: the wordmark, section heads and the Tracks / Artists / Albums tabs |
| `--font-body` | Everything you read |
| `--font-mono` | Play counts, times and stats |
| `--wdth-display`, `--wdth-mid`, `--wdth-head`, `--wdth-body`, `--wdth-mono` | The width each voice asks for, as a `font-stretch` percentage (75 compressed, 87 for the named peaks, 100 normal, 150 expanded) |
| `--weight-body`, `--weight-strong`, `--weight-display`, `--weight-head` | Weights for each voice |
| `--text-xs` … `--text-4xl`, `--text-numeral` | The type scale, and the size of the giant No. 1 numeral |

**Shape and layout.**

| Token | What it sets |
|---|---|
| `--radius-chip`, `--radius-art`, `--radius-card` | Corner rounding of pills, covers and cards |
| `--rule`, `--rule-heavy` | Hairline and heavy rule thickness (1px and 3px) |
| `--frame-1`, `--frame-2`, `--frame-3` | Day-strip cover sizes: a single play, a short run, a long run |
| `--container`, `--gutter`, `--margin-col` | Page width, side padding, and the home page's chart column |
| `--space-3xs` … `--space-4xl` | The spacing scale used everywhere |
| `--dur-micro`, `--dur-short`, `--dur-long` | Animation durations |

The full list, with the original values, is in [`tokens.css`](maloja/web/static/css/tokens.css).

**One catch with sizes:** Maloja shrinks some tokens on small screens (`--gutter`, `--frame-*`, `--text-numeral`, `--text-4xl` below 60rem). Your plain `:root` override wins at every width. To keep phones working, put size overrides inside your own media queries:

```css
:root { --frame-1: 88px; --frame-2: 132px; --frame-3: 176px; }
@media (max-width: 60rem) {
	:root { --frame-1: 72px; --frame-2: 100px; --frame-3: 128px; }
}
```

## Fonts

Maloja bundles Martian Grotesk and Martian Mono. To use your own fonts, put the files in `custom_css/fonts/`, declare them, then point the font tokens at them:

```css
@font-face { font-family: "My Sans"; src: url("/static_custom/css/fonts/MySans-VF.woff2") format("woff2"); font-weight: 100 900; font-stretch: 50% 200%; font-display: swap; }
@font-face { font-family: "My Mono"; src: url("/static_custom/css/fonts/MyMono.woff2") format("woff2"); font-weight: 100 900; font-display: swap; }

:root {
	--font-display: "My Sans", "Martian Grotesk", sans-serif;
	--font-body: "My Sans", "Martian Grotesk", sans-serif;
	--font-mono: "My Mono", "Martian Mono", monospace;
}
```

- **Each voice picks its width with `font-stretch`**, using the `--wdth-*` tokens as percentages. So both kinds of font work:
  - **A variable font with a width axis:** declare its range (`font-stretch: 50% 200%` above), then set `--wdth-display` to a compressed width and `--wdth-head` to a wide one. The numbers are the font's own axis values, which differ between families: check the font's named widths. [`dev/ui/custom-css-gt-flexa-variable.example.css`](dev/ui/custom-css-gt-flexa-variable.example.css) does this.
  - **Static fonts, one file per width:** declare every file under **one** family name, each with its own `font-stretch` and `font-weight`. The browser picks the nearest width and weight for each voice. Set the `--wdth-*` tokens to the widths you declared. [`dev/ui/custom-css-gt-flexa.example.css`](dev/ui/custom-css-gt-flexa.example.css) does exactly this.
  - **A family with only one width:** declare it once and set every `--wdth-*` token to `100`. Ranks and titles then run at normal width.
- **Figures** (play counts, times) stay in `--font-mono` so columns line up. If you swap the mono, pick one with even-width digits.
- **Weights:** declare only the weights the site uses: 400 (body), 700 (strong text, heads), 900 (display), plus 500 if you use the admin pages. The browser rounds `--weight-strong: 600` up to 700, and `--weight-display: 850` up to 900.
- Only use font files your licence allows you to serve from your own server.

## Wrapped

The yearly Wrapped page takes its colour from your top album cover. To fix its hue instead (0 to 360):

```css
body.wrapped-page { --wrapped-hue: 210; }
```

Its other tokens (`--color-paper`, `--color-ink`, `--color-accent`, the fonts) can be overridden on `body.wrapped-page` the same way.

## When you need a selector

If no token does what you want, style the element directly. These class names are the stable ones, and they describe what an element *is*:

| Part | Selectors |
|---|---|
| Masthead | `.mast`, `.wordmark`, `.nav`, `.search` |
| Footer | `#footer` |
| Page heads | `.page-head`, `.block-head` |
| Home diary, and "Last scrobbles" on entity pages | `.diary`, `article.day`, `.day-date`, `.strip`, `.frame` (`.s2`, `.s3` for runs, `.rest` for "and N more"), `.print` (the cover), `.cap` (the note under a cover), `.loupe` ("Most played") |
| The No. 1 | `.number-one`, `.numeral`, `.lockup`, `.facts` |
| Rankings | `table.ranking`, `.rank`, `span.move`, `td.c-plays` |
| Honours | `.cert` (`.cert-gold`, `.cert-platinum`, `.cert-diamond`), `.medal` |
| Artist, track and album pages | `.entity-head`, `.portrait`, `.ident`, `figure.ridge` (the plays-per-month chart: `.terrain` fill, `.line`), `.summits` (its named peaks) |
| Admin and Library | everything under `.library` |

Only the Wrapped page has its own body class (`body.wrapped-page`). To style one kind of page, use `:has()`:

```css
body:has(.entity-head) .block-head h2 { letter-spacing: 0.02em; }   /* artist, track and album pages */
```

Markup can change between Maloja versions. After an upgrade, check anything you styled with selectors; token overrides keep working.

## Keep it working

- **Contrast:** body text needs at least 4.5:1 against its background, and large text and icons 3:1. Check text against `--color-paper` and `--color-paper-2`, in both light and dark.
- **Honour colours mean honours.** Don't reuse gold, platinum and diamond for anything else, or certifications stop standing out.
- **Don't hide admin controls** (the icons in the entity header and in table rows, the reparse and delete buttons) or the search box. Scripts rely on them.
- **Avoid `!important`.** Your file already loads last, so a selector as specific as Maloja's wins. Reach for `!important` only when a rule refuses to change, and keep it to that one rule.
- **Check phones.** Look at the home page and a chart page about 390px wide, and make sure nothing scrolls sideways at 320px.

## Examples

**A different signal colour, tuned for each mode:**
```css
:root {
	--color-accent: light-dark(oklch(52% 0.17 155), oklch(72% 0.15 155));
	--color-focus: var(--color-accent);
}
```

**Warm paper and ink, like newsprint:**
```css
:root {
	--color-paper: light-dark(oklch(96% 0.015 85), oklch(17% 0.01 70));
	--color-paper-2: light-dark(oklch(93% 0.018 85), oklch(20% 0.012 70));
	--color-paper-3: light-dark(oklch(89% 0.02 85), oklch(24% 0.014 70));
	--color-ink: light-dark(oklch(22% 0.015 60), oklch(93% 0.012 80));
	--color-rule: light-dark(oklch(84% 0.02 80), oklch(32% 0.012 70));
}
```

**Always dark, with square covers and pills:**
```css
:root {
	color-scheme: dark;
	--radius-art: 0;
	--radius-chip: 4px;
}
```

## For AI agents

You've been asked to restyle a user's Maloja. Follow these steps:

1. **Ask what they want** if it isn't clear: colours, fonts, light or dark, size or density. Offer the examples above as starting points.
2. **Write one file**, `custom_css/theme.css`, in the folder from [Where the files go](#where-the-files-go). **Never edit Maloja's own files** (`maloja/web/…`). Upgrades overwrite them, and the site's own design stays the reference for everyone else.
3. **Tokens first.** Read [`tokens.css`](maloja/web/static/css/tokens.css) for the full list and original values, and change tokens before writing selectors. Use selectors from [When you need a selector](#when-you-need-a-selector) only for what no token covers.
4. **Cover both modes.** Give colour tokens `light-dark(light, dark)` values, unless the user wants a single fixed mode. In that case, set `color-scheme`.
5. **Keep sizes responsive.** Pair any size override with a `max-width: 60rem` media query, as shown under [The tokens worth knowing](#the-tokens-worth-knowing).
6. **Check contrast with numbers,** not by eye: text on `--color-paper` and `--color-paper-2` at 4.5:1 or more, in both modes. Say what you checked.
7. **Tell the user how to see it:** restart Maloja if the file is new, then hard-reload. If you can open a browser, look at the home page, a chart page and an artist page, in light and dark, at desktop and phone widths.
8. **Explain what you changed** in plain words, and how to undo it (delete or rename the file, then restart).
