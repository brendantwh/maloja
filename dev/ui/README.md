# UI work on Maloja

Read this, and [`DESIGN.md`](../../DESIGN.md) at the repo root, before touching anything in `maloja/web/`.

- **`DESIGN.md`** is the design language: tokens, faces, voices, objects and their rules. It is locked. Change it on purpose, and then change the code to match.
- **This file** holds the decisions behind the design, the wiring scripts depend on, the lessons the build paid for, and the dev tools in this folder.

## Where things live

| What | Where |
|---|---|
| Tokens (colour, type, space, honours) | `maloja/web/static/css/tokens.css` |
| Main stylesheet | `maloja/web/static/css/maloja.css` |
| Admin and Library styles | `maloja/web/static/css/admin.css` (everything under `.library`) |
| Wrapped, the one sanctioned variant | `maloja/web/static/css/wrapped.css`, `wrapped.jinja`, `static/js/wrapped.js` |
| Site shell (masthead, nav, search, footer) | `maloja/web/jinja/abstracts/base.jinja` |
| Shared macros (numbers, certifications, covers, the day strip, chart movement, rank cells) | `maloja/web/jinja/snippets/ui.jinja` |
| Bundled fonts (Martian Grotesk and Martian Mono, OFL) | `maloja/web/static/fonts/` |
| "Does this cover have art?" | `images.has_image(track=…\|album=…\|artist=…)` in `maloja/images.py` |

Every stylesheet starts with a Hallmark stamp: comment lines recording the system, what was dropped from the old site and why, and dismissed lint findings. Keep it current when you drop or waive something.

## Decisions (settled; reopen only with the owner)

1. **Direction:** a trade chart sheet, with a contact strip of covers for every day and peaks named after what led them. Light and dark, following the device.
2. **Home page:** the diary leads. It shows the last N days as strips of covers (`startpage_days`, default 7, clamped to 1 to 31), with the chart in the margin. The chart's default period follows `default_range_startpage`.
3. **Left the home page:**
   - The "Featured" module is gone.
   - The 12-year Pulse lives on `/pulse` and the entity pages.
   - The "Today / This week …" totals line moved to the top of the Scrobbles page.
   - The cover mosaics are gone everywhere.
4. **Kept from the old site, in the new look:**
   - Certifications (gold, platinum, diamond), counted on all-time plays whatever period a chart shows.
   - Year-end medals and weeks at No. 1.
5. **Themes are gone:** so are the `theme` setting and `css/themes/`. Custom CSS from the data directory's `custom_css/` folder stays. It loads last in `<head>`, and the tokens sit in `:where()`, so a plain `:root {}` override wins.
6. **Fonts:**
   - The repo bundles Martian Grotesk and Martian Mono. A licensed face is never committed: its licence forbids public repos. An instance adds it through its own custom CSS (see `custom-css-gt-flexa.example.css`).
   - Figures use the Mono, because Martian Grotesk's digits are proportional and it has no `tnum` feature.
7. **Wrapped** keeps its structure (story intro, summary, year switcher, four states). Its accent and paper tint take the hue of the year's top cover, at fixed lightness and chroma.
8. **Settings:**
   - Removed: `theme`, `charts_display_tiles` and `show_play_number_on_tiles`. Doreah ignores leftover keys in an old `settings.ini`.
   - Kept: `album_showcase` and `display_art_icons`.
   - Added: `startpage_days`.
9. **Search** waits 250ms after typing, down from 1000ms. Queries took a median of 0.5ms on the seed library, and `search.js` drops stale responses. Re-time it on a much larger library before going lower.
10. **Home screen app:**
    - The site works as an iOS web app: `static/manifest.webmanifest`, an opaque `apple-touch-icon`, and the `apple-mobile-web-app-*` and `theme-color` tags.
    - There is deliberately no `viewport-fit=cover`, so iOS keeps the page clear of the notch itself.
11. **Chart tabs and period switches** swap the page's `[data-swap]` region in place (`swap.js`), so the scroll stays put. Page numbers are ordinary links, so the next page opens at its top.
12. **Admin icons** (edit, merge, associate, rules) sit in the entity header under the facts, not in a bar above the page.
13. **The logo** is a ridge of two summits, the later one higher, standing on the ink rule. It's the plays-per-month chart in small, and it makes an M (and the Maloja Pass is a mountain pass).
    - It's one fixed shape, the same on every install. A logo drawn from each user's own listening was tried and dropped: an empty or sparse history draws a flat line or a lone spike, and phones keep a home-screen icon as it was when it was added.
    - Small sizes (the browser tab) use the solid ridge; the home-screen icons draw it as the chart is drawn, a line over a tint. Below about 48px the line and tint blur together.
    - The masthead keeps the plain wordmark. The old yellow ring is only left in `png/favicon_large.png`, for the browser scrobbler's icons (`dev/update_scrobbler.sh`).

## Lessons the build paid for

- **All time:** an unlimited range encodes as *no* range, so `mlj_uri.create_uri(…, {'timerange': alltime})` falls back to the default period. Spell out `?in=alltime`.
- **No artwork:**
  - Templates only get `/image?…_id=N` URLs, which can't tell art from placeholder. Use `images.has_image`.
  - A frame with no art shows its title in the compressed face. A 44px thumbnail shows only the first letter.
  - With `fancy_placeholder_art` on, every cover counts as having art, because `/image` always serves a picture.
- **Day strips:**
  - Back-to-back plays sharing a cover merge into one frame (×n). The frame is named and linked as the album only when it holds different tracks; one track on repeat stays that track.
  - Every frame carries a note underneath: time, title (two lines at most), then the artist unless the page already names it. The note keeps a fixed height, so frames of different sizes still stand on one line. Phones keep 72px frames so a title fits.
  - The strip stops at 24 frames, then shows an "and N more" frame linking to that day's scrobbles.
  - "Most played" shows only when the top count is 2 or more.
- **Entity "Last scrobbles"** groups the newest plays into days. When the fetch runs out inside the oldest day, that day is loaded whole, so its count is never short.
- **Grid areas:** `.kinds` and `.ranges` carry `grid-area` names. Reset them (`grid-area: auto`) wherever they are reused outside the chart head.
- **Mono** goes on figures only. Put it on `td.c-plays`, never on the `th`.
- **Voices** live in one rule block, so a licensed family needs only tokens. Long expanded heads run wide, so keep them short.
- **Static files** carry `?v=<fingerprint>` and are cached for a year. Any new stylesheet or script needs `?v={{ asset_version }}` too, or an upgrade can serve stale files for an hour.
- **Album counts on an artist's page** include only that artist's tracks on a shared album. Don't use them for certifications.

## Wiring that must survive

Edit markup in place. Never drop an `id`, `name`, `href`, `data-*` attribute or handler that a script reads, unless you update the script in the same commit.

- **`edit.js`:**
  - Reads `#main_entity_name`; `.iconsubset`, `.listrow`, `.track` and `.artist_in_trackcolumn`; `[data-entity_id]`, `data-entity_type` and `data-entity_name`.
  - Toggles the state classes `changed`, `removed`, `active`, `marked_for_merge`, `marked_for_associate`, `somethingmarked_for_merge`, `somethingmarked_for_associate` and `sources_marked_for_associate`.
  - Delete and reparse walk a fixed number of `parentElement`s from the icon to the row, so keep that depth.
- **`search.js`:** `#searchinput` (`oninput=search`, `onblur=clearresults`), `#resultwrap` (`.hide`), and `#searchresults_artists`, `#searchresults_tracks` and `#searchresults_albums`.
- **`notifications.js`:** `#notification_area`.
- **`neopolitan.js`** (minified, third-party; leave it alone):
  - Reads `.changeable-image` with `data-uploader` for the drag-and-drop image upload in admin mode. `upload.js` shows the preview in the portrait.
  - Also reads `.seekable`, `.scrollseekable`, `.update`, `.no-intercept` and `[data-hotkey]`.
- **`manualscrobble.js`:** `#album`, `#albumartists`, `#albumartists_td`, `#artists`, `#artists_td`, `#notification`, `#scrobble_datetime`, `#searchresults`, `#title`, `#use_custom_time` and `#use_track_artists_for_album`.
- **`library.js`:** `.library`, `.help`, `.tip`, `.menu`, `[data-menu]`, `[data-items]`, `[data-k]`, `[data-click]`, `#lib-drawer-body`, `.open` and `#footer`.
- **`wrapped.js`:**
  - Reads `#wrapped`, `#wrapped-data` and `[data-story-open|close|next|prev|restart|status]`.
  - Also uses `.story-stage`, `.story-hint`, `.card`, `.progress span`, `.js`, `.has-js`, `.story-open`, `.done`, `.is-current`, `.on-field`, `#footer` and `#icon_bar`.
  - Depends on `--cover-hue` and `--wrapped-hue`.
- **`swap.js`:**
  - Swaps the element with `[data-swap][id]`. Links inside `.kinds`, `.ranges:not(.paginate)` and `.dateline` are the switches.
  - Swapped regions must not hold inline `<script>`, which wouldn't run after a swap.
- **Login:** `/login` is Maloja's own `login.jinja` (`server.py` replaces doreah's login page).
- **Footer links:** the admin-only Multi Scrobbler and Homepage links in `base.jinja` are the owner's. Keep them as they are.

## Dev tools in this folder

| File | What it does |
|---|---|
| `seed.py` | Fills an empty data directory with about 40,000 fictional scrobbles over eight years, ending now, plus generated cover art |
| `capture-html.sh` | Saves every route of the dev server as rendered HTML, logged out and in admin mode, for linting or before/after comparisons |
| `make-icons.py` | Draws the logo from its coordinates and writes every icon: `svg/logo.svg`, `ico/favicon.ico` and the three home-screen PNGs. Prints the paper colours for the manifest and `theme-color`. Run it again when the logo or a colour token changes. |
| `custom-css-gt-flexa.example.css` | The shape of an instance's licensed-font override: the `@font-face` rules, then the type tokens |

The seed data has deliberate quirks to test against:

- "Marrow & Tide" and "Odile & the Night Shift" get split into two artists by the parser.
- There are Korean and Japanese names (윤슬, 夜明けのサイン).
- Two artists have no image (one is Velvet Ultrasound), and one album has no art.

### A dev server with seed data

Run these from the repo root. Metadata lookups are off, so nothing leaves the machine. The admin password exists only for this dev copy.

```sh
mkdir -p <dev data dir>
MALOJA_DATA_DIRECTORY=<dev data dir> MALOJA_SKIP_SETUP=yes uv run python dev/ui/seed.py

MALOJA_DATA_DIRECTORY=<dev data dir> MALOJA_SKIP_SETUP=yes MALOJA_HOST=127.0.0.1 MALOJA_PORT=42110 \
MALOJA_DEV_MODE=true MALOJA_FORCE_PASSWORD=redesign-dev MALOJA_METADATA_PROVIDERS=none \
uv run python -m maloja run
```

- Dev mode reloads templates and tells browsers to revalidate static files. It does not reload Python: restart after changing `conf.py`, `images.py` or `server.py`.
- The `custom_css/` file list is read once at startup.
- **Admin mode for curl:** `POST /auth/authenticate` with `user=admin&password=redesign-dev`, then send `Cookie: maloja_sessiontoken=<token>; adminmode=true`.

## Checks for UI changes

1. **Tests:** `uv run pytest`. `tests/test_pages.py` renders every route logged out and as admin. Page-specific behaviour is tested in `tests/test_start.py`, `test_charts.py`, `test_entities.py` and `test_scrobbles.py`.
2. **Look at the pages you touched:**
   - Light and dark, at 1440×900 and at 390×844 (phone layout, 2× pixels).
   - No sideways scroll at 320px.
   - Tap targets are 44px on phones.
   - Keyboard focus reaches every new control.
3. **Edge data:** an artist with no image, Korean and Japanese names, an album with no art, a day with more than 24 frames, an empty today, and all-time ranges.
4. **Hallmark** (if you use it): `DESIGN.md` is the locked system. Lint rendered HTML from `capture-html.sh`, not `.jinja` files. Rewrite the stylesheet links to local paths first, or the linter can't see them.

## Later, not done yet

- Keyboard navigation in search results
- A new `screenshot.png` for the README
- Moving the owner's footer links into a setting
