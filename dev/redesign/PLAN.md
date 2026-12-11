# Frontend redesign: build plan and handoff

This is the working plan for the full UI redesign of Maloja's web frontend (`maloja/web/`). The design is decided and locked in `DESIGN.md` at the repo root; this file says how to build it, what to keep, and how to check it. Read both before touching anything.

## 1. Status

- **Branch:** `feature/frontend-redesign`, branched from `master` at `b23f64f`. Worktree: `~/Projects/_worktrees/maloja/feature-frontend-redesign` (the main checkout is `~/Projects/maloja`).
- **Done and committed:** the design (`DESIGN.md`), its tokens (`maloja/web/static/css/tokens.css`), the bundled fonts (`maloja/web/static/fonts/`, Martian Grotesk and Martian Mono, OFL), the approved prototype D as a live reference (section 4), dev tooling in `dev/redesign/`, and this plan.
- **Built and committed:** steps 1 to 5 of section 9 (with 4a), plus two fixes found on the way: the error page needs `request` for its admin footer, and dev mode now sends `no-cache` for static files, so CSS edits show without a restart.
  - The old page bodies still render under the new shell, styled by the LEGACY section of `maloja.css`. Each later step deletes the legacy rules its pages no longer need.
- **Left uncommitted in the worktree on purpose** (an attempt to clean them up was blocked by a safety check; decide what to do with them):
  - `maloja/pkg_global/conf.py` and `settings.md` add the `startpage_days` setting (exactly the change step 4 needs, section 7). Keep it for step 4, or `git checkout --` both and redo it there.
  - `maloja/web/jinja/proto_{a,b,c}_*.jinja` and `maloja/web/static/css/proto_{a,b,c}.css`: the rejected prototypes. The owner approved deleting them; they are untracked, so `rm` them.
  - `.hallmark/`: Hallmark's working files, now git-ignored. `.hallmark/before.json` is the baseline record of the old site (section 6), needed for the final `--kept` check.

## 2. Decisions the owner made (do not re-open)

1. **Direction:** prototype D. The chart-sheet look (prototype A) with the day strips of C and the named peaks of B. Light and dark, following the device.
2. **Home page:** the diary leads. The last N days as strips of covers (N = new setting `startpage_days`, default 7), with the chart in the margin. The chart's default period follows the existing `default_range_startpage` setting.
3. **Leaving the home page, approved:** the "Featured" module (dropped), the 12-year Pulse (lives on `/pulse` and the entity pages), the "Today 7, This Week 133 …" totals line (moves to the top of the Scrobbles page). The cover mosaics are gone everywhere.
4. **Kept from the old site, in the new look:** certifications (gold, platinum, diamond) and medals (years at #1, #2, #3), weeks at #1. Not kept: the old logo notch, the mosaics, Ubuntu.
5. **Themes:** the `theme` setting and `css/themes/` go. Custom CSS from the data directory's `custom_css/` folder stays, loaded last, and must be able to override every token.
6. **Fonts:**
   - The repo bundles Martian Grotesk and Martian Mono (OFL).
   - The owner's instance uses GT Flexa and GT Flexa Mono, which are licensed and loaded through the instance's own custom CSS. **Paid font files are never committed:** the licences forbid public repos.
   - There are four type voices (DESIGN.md "Faces"). Figures go in the Mono because Martian Grotesk's digits are proportional and it has no `tnum` feature.
7. **Wrapped is in scope:**
   - Restyle it into the system, keeping its structure: the story intro, the summary, the year switcher, and its four states.
   - Keep its cover colour. The accent and a paper tint take the year's top cover hue, at fixed lightness and chroma. It is the one sanctioned variant.
8. **Settings:** remove every setting the redesign makes irrelevant: `theme`, `charts_display_tiles`, `show_play_number_on_tiles`. Keep `album_showcase` (album grid or ranked list on artist pages) and `display_art_icons` (thumbnails on or off). Add `startpage_days`.
9. **Files that were already dead before this work:** delete them in their own commit: `maloja/web/static/js/datechange.js` (no template has `#dateselect_from`/`#dateselect_to`), `static/ico/favicon_old.ico`, `static/png/favicon_old.png`, `static/png/favicon_large.png`, `static/png/star_alt.png`. Nothing references them (checked with grep across `maloja/`, `README.md`, `container/`, `Containerfile`).
   - **Except** `favicon_large.png`: `dev/update_scrobbler.sh` builds the browser scrobbler's icons from it, which the first grep missed. The owner decided to keep it: step 12 leaves it alone.
10. **Search delay:** cut it from 1000ms to 250ms.
    - The condition was "if the performance is there". In-process timing on the seed data (`dev/redesign/time_search.py`) gave a median of 0.5ms and a maximum of 22ms per query.
    - `search.js` already drops stale responses.
    - The seed library is small (about 23 artists and 130 tracks). Re-time it if a larger library is available.
11. **Home screen app (added during the build):** the site must work as an iOS web app, added through Share, Add to Home Screen.
    - A manifest (`static/manifest.webmanifest`, standalone), an opaque `apple-touch-icon` and the `apple-mobile-web-app-*` and `theme-color` tags in `base.jinja`.
    - The icons are the current logo on the light paper, built by `dev/redesign/make-icons.py`. Rebuild them from the new icon when it exists (section 11).
    - No `viewport-fit=cover`: iOS then keeps the page clear of the notch and the home indicator itself, so no safe-area padding is needed.

## 3. Ground rules (the owner's, plus what this environment allows)

- **Commits:** Conventional Commits, subject line only, no `docs:` commits (fold doc changes into the commit they belong to). Each commit leaves the site working. Commit only when the owner asks; never push unasked.
- **Diffs:** surgical. Every changed line traces to this plan. Mention dead code; delete only what a change made unused (or what section 2 lists).
- **Python:** always `uv run python …`. Bare `python`/`python3` is blocked by a hook.
- **Tests:** guard user-visible behaviour, fewer and sharper. For a bug fix, add one test per failure mode, and verify it fails without the fix.
- **Browsers:** a hook forbids running installed browsers, Puppeteer or Playwright from the shell. Obscura is allowed but its layout engine is too weak: it collapses CSS grid and renders no CJK. So:
  - Hallmark's render tier (`sloplint --render`, `capture.mjs`) cannot run. Say so in every handoff; never claim a render pass.
  - For visual checks, use the **Cra MCP tools**: `tab_open` with `windowless: true, clean: true`, **only on `http://127.0.0.1:42110`**, then `page_viewport` and `page_screenshot`. The owner approved this. Close tabs when done.
- **Worktree guard:** the session may refuse compound shell commands that touch paths outside the worktree. Use absolute paths and simple, separate commands.
- **Long-running server:** background commands stop after 2 hours. Ask the owner to run the dev server in their own terminal (section 5).

## 4. Reference: prototype D (committed, live, temporary)

These files are the approved design, built against real data. Port from them; do not ship them. **Delete them in the cleanup commit (step 12).**

| File | Route |
|---|---|
| `maloja/web/jinja/proto_d_base.jinja` | The shell: masthead, nav, search, footer, custom CSS loop, and a prototype-only `?font=flexa` switch with a cookie |
| `maloja/web/jinja/proto_d_macros.jinja` | `fmt`, `trackcert`/`albumcert`/`certchip`, `noart`, `cover`, `day` (the day strip) |
| `maloja/web/jinja/proto_d_home.jinja` | `/proto_d_home`: diary plus margin chart |
| `maloja/web/jinja/proto_d_charts.jinja` | `/proto_d_charts?in=…&chart=tracks\|artists\|albums` |
| `maloja/web/jinja/proto_d_artist.jinja` | `/proto_d_artist?artist=Hana+Seo` |
| `maloja/web/static/css/proto_d.css` | All of D's styles. The token block now lives in `tokens.css`; the rest becomes `maloja.css`. |

Lessons already paid for in D. Keep them in the real build:

- **All time:** an unlimited range encodes as *no* range, so `mlj_uri.create_uri(…, {'timerange': alltime})` falls back to the default. Spell out `?in=alltime` (D's `range_url` macro). Check whether the old templates share this bug.
- **No artwork:** the template only gets `/image?…_id=N` URLs, which redirect later, so it cannot tell art from placeholder. D reads the image cache directly (`images.get_image_from_cache`, a value of `None` means no art). The real build adds `images.has_image(track=…|album=…|artist=…)` in `maloja/images.py` and uses that.
  - A frame with no art shows its title in the compressed face.
  - A 44px thumbnail shows only the first letter, via `::first-letter` on a block span.
- **Day strips:** a run of plays from the same cover merges into one frame (×n). Cap at 24 frames, then show an "and N more plays" frame linking to that day's scrobbles. Show "Most played" only when the top count is 2 or more.
- **Grid areas:** A's `.kinds` and `.ranges` carry `grid-area` names. Reset them (`grid-area: auto`) anywhere they are reused outside the chart head, or they scramble the grid.
- **Mono:** only on figures. Use `td.c-plays`, never the `th`.
- **Voices:** live in one rule block, so a licensed family needs tokens only. Long expanded heads run wide, so keep them short.

## 5. Dev environment

- **Seed data:** `dev/redesign/seed.py` builds a throwaway data directory with about 41,700 fictional scrobbles (2018 to 2026) and generated covers. The data has deliberate quirks:
  - "Marrow & Tide" and "Odile & the Night Shift" get split into two artists by the parser.
  - There are Korean and Japanese artists.
  - Two artists have no image, and one album has no art.
  ```sh
  mkdir -p ~/Projects/_worktrees/maloja/_redesign-dev/data
  MALOJA_DATA_DIRECTORY=~/Projects/_worktrees/maloja/_redesign-dev/data MALOJA_SKIP_SETUP=yes uv run python dev/redesign/seed.py
  ```
  The data directory already exists at that path; re-seed only if it is gone. Its "now" is fixed at 2026-12-09 17:00 UTC, so delete future rows if needed.
- **Server** (localhost only, metadata lookups off so nothing leaves the machine; the admin password exists only for this dev copy):
  ```sh
  MALOJA_DATA_DIRECTORY=/Users/bt/Projects/_worktrees/maloja/_redesign-dev/data MALOJA_SKIP_SETUP=yes MALOJA_HOST=127.0.0.1 MALOJA_PORT=42110 MALOJA_DEV_MODE=true MALOJA_FORCE_PASSWORD=redesign-dev MALOJA_METADATA_PROVIDERS=none uv run python -m maloja run
  ```
  - Dev mode reloads templates, but not Python. Restart after changing `conf.py`, `images.py` or `server.py`.
  - Static files are cached: bump `?v=` while iterating.
  - The `custom_css/` file list is read once at startup.
- **Admin mode for curl:** `POST /auth/authenticate` with `user=admin&password=redesign-dev`, then send `Cookie: maloja_sessiontoken=<token>; adminmode=true`. `dev/redesign/capture-html.sh <outdir>` saves every route as rendered HTML, public and admin.
- **Licensed fonts on this machine:** the GT Flexa trial files and their override live in the dev data directory at `custom_css/fonts/`, outside the repo. `dev/redesign/custom-css-gt-flexa.example.css` shows the shape of that override. Trial files are for local evaluation only.

## 6. Hallmark procedure

The skill lives at `~/.claude/skills/hallmark`. This is a `redesign` run (`references/redesign.md`) at full depth, on a custom direction. `DESIGN.md` is now the locked system, so every page defers to it.

- **Stamp:** the first lines of every stylesheet carry the Hallmark stamp and critique line. Copy the shape from `proto_d.css` lines 1 to 8, including its waivers and dismissals.
- **Static checks:** `node ~/.claude/skills/hallmark/scripts/sloplint.mjs <files> --scope app`. Fix every FAIL, then fix or waive every REFLEX.
  - Lint the rendered HTML, not the `.jinja` files, which it can't read: curl the page, then rewrite its `/static/css/x.css?v=N` link to a relative file path, or the linter cannot see the stylesheet and reports false FAILs (26a, 34).
- **Baseline:** `.hallmark/before.json` was recorded from the old site with 790 links, 58 fields, 324 handlers and 8 script hooks.
  - At the end, capture the new site (`capture-html.sh`) and run `sloplint <html dir> maloja/web/static/css --kept --scope app`. Restore anything reported missing, or record it in the stamp as `dropped …` with the reason (section 2 lists the approved drops).
  - If `.hallmark/` is gone, regenerate the baseline from `b23f64f` before changing any template.
- **Per page:** look at light and dark, at 1440×900 and at 390×844 (`mobile: true`, `deviceScaleFactor: 2`), and walk the judged gates in `references/gates.md` §5.

## 7. Wiring that must survive

Edit markup in place. Never drop an `id`, `name`, `href`, `data-*` or handler a script reads, or update the script in the same commit.

- **`edit.js`:** `#main_entity_name`; `.iconsubset`, `.listrow`, `.track`, `.artist_in_trackcolumn`; the state classes `changed`, `removed`, `active`, `marked_for_merge`, `marked_for_associate`, `somethingmarked_for_merge`, `somethingmarked_for_associate`, `sources_marked_for_associate`; `[data-entity_id]`, `data-entity_type`, `data-entity_name`.
  - Inline handlers: `deleteScrobble`, `toggleDeleteConfirm`, `reparseScrobble`, `toggleReparseConfirm`, `editEntity`, `doneEditing`, `markForMerge`, `unmarkForMerge`, `markForAssociate`, `umarkForAssociate`, `merge`, `associate`, `removeAssociate`, `cancelMerge`, `cancelAssociate`.
  - The admin icon sets (`icons/*.jinja` in the `icon_bar` block) move into an admin toolbar in the entity header.
- **`search.js`:** `#searchinput` (`oninput=search`, `onblur=clearresults`), `#resultwrap` (`.hide`), `#searchresults_artists`, `#searchresults_tracks`, `#searchresults_albums`. Change the debounce from 1000 to 250 (section 2).
- **`notifications.js`:** `#notification_area`.
- **`neopolitan.js`:** `.changeable-image` (+ `data-uploader`, drag-and-drop image upload in admin mode), `.seekable`, `.scrollseekable`, `.update`, `.no-intercept`, `[data-hotkey]`. `upload.js` goes with it.
- **`manualscrobble.js`:** `#album`, `#albumartists`, `#albumartists_td`, `#artists`, `#artists_td`, `#notification`, `#scrobble_datetime`, `#searchresults`, `#title`, `#use_custom_time`, `#use_track_artists_for_album`.
- **`library.js`:** `.library`, `.help`, `.tip`, `.menu`, `[data-menu]`, `[data-items]`, `[data-k]`, `[data-click]`, `#lib-drawer-body`, `.open`. It **reads `#footer`**: update it to the new shell.
- **`wrapped.js`:** `#wrapped`, `#wrapped-data`, `[data-story-open|close|next|prev|restart|status]`, `.story-stage`, `.story-hint`, `.card`, `.progress span`, `.js`, `.has-js`, `.story-open`, `.done`, `.is-current`, `.on-field`. It **reads `#footer` and `#icon_bar`**: update it to the new shell. `--cover-hue` and `--wrapped-hue` stay.
- **Login page:** `doreah`'s login page (`/login`) loads `/maloja.css` (set at `maloja/pkg_global/conf.py:363`). The new main stylesheet must keep that name and work on its own. Let it `@import url("/tokens.css")`, and preload `tokens.css` in `base.jinja`. Curl `/login` to see its markup.
- **Custom CSS:** `base.jinja` loads `conf.custom_css_files` from `/static_custom/css/`, last in `<head>`. Keep that order; the tokens use `:where()` so a plain `:root {}` override wins.
- **Footer links:** the admin-only Multi Scrobbler and Homepage links in `base.jinja` (LAN and tailnet URLs) are the owner's. Keep them as they are.
- **Images:** replace LazyLoad (`.lazy` + `data-bg` divs, `lazyLoadInstance`) with `<img loading="lazy" width height alt="">`. The first visible image gets `loading="eager"` and `fetchpriority="high"`.
- **`defaultpicks`** (a script global in `base.jinja`) goes with `statselect.js`. Ranges become links with the state in the URL.

**Known bug:** in admin mode, any 404 renders "Critical error while processing request" instead of the error page (e.g. `/this_does_not_exist` with the admin cookie). Step 1 fixes it.

## 8. File-by-file plan

**New**

| File | Notes |
|---|---|
| `DESIGN.md`, `maloja/web/static/css/tokens.css`, `maloja/web/static/fonts/*` | Done (this commit) |
| `maloja/web/static/css/admin.css` | Admin and Library styles, ported from `library.css` into the tokens. Replaces `library.css`. |
| `maloja/web/jinja/snippets/ui.jinja` | Shared macros ported from `proto_d_macros.jinja`: numbers, certification chips, cover frame, day strip, movement, rank cell |
| `tests/test_pages.py` | Every route renders 200 without an error page, logged out and in admin mode (`tests/test_server.py` has a WSGI `get` helper; `conftest.py` has empty-database fixtures) |

**Rewritten** (same file, same route, same wiring)

| Area | Files |
|---|---|
| Shell | `abstracts/base.jinja`, `static/css/maloja.css` (the new main stylesheet; keep the name, see section 7) |
| Home | `start.jinja` (diary plus margin chart, from `proto_d_home`). The diary links to Scrobbles. |
| Entities | `artist.jinja`, `track.jinja`, `album.jinja`; `partials/info_*`, `awards_*`, `album_showcase`, `list_tracks` (header, Honours, plays-per-month with named peaks, rank by year, last days played, tracks, albums, from `proto_d_artist`). Track and album pages follow the same anatomy. |
| Charts | `charts_tracks/artists/albums.jinja`, `partials/charts_*.jinja`, `top_*.jinja`, `partials/top_*`. The chart sheet from `proto_d_charts`. Keep the three routes: the Tracks/Artists/Albums tabs link between them. Keep filters (`artist=`, associated/separate), pagination and the "View #1" links. |
| Over time | `pulse.jinja`, `performance.jinja`, `partials/pulse.jinja`, `partials/performance.jinja` (the named-peak chart plus a table) |
| Scrobbles | `scrobbles.jinja`, `partials/scrobbles.jinja`: grouped by day, dense rows (time, cover, track), admin reparse and delete kept. The range totals line moves here. |
| Controls | `snippets/timeselection.jinja` (range links with `aria-current`, previous and next period), `pagination.jinja`, `entityrow.jinja`, `filterdescription.jinja` |
| Other pages | `about.jinja`, `error.jinja`, `wait.jinja`; the login page through `maloja.css` |
| Admin | `abstracts/admin.jinja` (tab row), `abstracts/library.jinja`, all 14 `admin_*.jinja`. `admin_settings` and `admin_apikeys` render doreah-generated forms, so style their markup. |
| Wrapped | `wrapped.jinja`, `static/css/wrapped.css`, the DESIGN.md variant. Martian voices replace Ubuntu. |

**Small edits:** `library.js`, `wrapped.js` (new shell), `search.js` (markup and the 250ms debounce), `notifications.js` (toast classes, if needed), `maloja/images.py` (`has_image`), `maloja/server.py` (the 404 fix), `maloja/pkg_global/conf.py` and `settings.md` (section 2, point 8).

**Settings code:**

- **Add:** `"startpage_days":(tp.Integer(), "Days on the Startpage", 7, "How many days of listening the start page shows, newest first"),` after `default_step_pulse`, plus the matching `settings.md` row. Clamp it to 1 to 31 in the template.
- **Remove:** `theme`, `charts_display_tiles`, `show_play_number_on_tiles`, from `conf.py` and `settings.md`. First check what doreah does with an unknown key still sitting in an existing `settings.ini`; startup must not break.

**Deleted, because the redesign leaves them unused**

- `css/grisons.css`, `css/grisonsfont.css`, `css/startpage.css`, `css/library.css`, `css/themes/` (3)
- `jinja/startpage_modules/` (6), `partials/charts_*_tiles.jinja` (3)
- `js/statselect.js`, `js/lazyload17-8-2.min.js`
- `static/ttf/` (Ubuntu ×8 and `LICENCE.txt`)
- `png/chartpos_*.png` (4), `png/star.png`
- Prototype D (section 4)

Keep `favicon.ico` and `favicon.png` (browser icon), the `svg/placeholder_*` (still served by `images.py`), and `txt/robots.txt`.

## 9. Commit order

Each step leaves the site working. Check each step (section 10) before moving to the next.

1. `fix(web)`: show the 404 page to logged-in admins instead of crashing, with one test that fails without the fix
2. `test(web)`: check every page renders, logged out and as admin
3. `feat(web)`: the tokens, fonts and new site shell (`base.jinja`, `maloja.css`, the search dropdown and its 250ms delay, removing the `theme` setting). Old page bodies still render inside the new shell.
4. `feat(web)`: the start page as a diary of the last days with the chart beside it (`startpage_days`, `ui.jinja`, `images.has_image`; delete `startpage_modules/`)
4a. `feat(web)`: Maloja can be added to the home screen as an iOS web app (section 2, point 11)
5. `feat(web)`: the chart and top pages (delete the tile partials and the two tile settings)
6. `feat(web)`: the artist, track and album pages (Honours, named peaks, recent days; `statselect.js` stops being used here)
7. `feat(web)`: the pulse, performance and scrobbles pages (range totals move to Scrobbles)
8. `feat(web)`: the about, error, wait and login pages
9. `feat(web)`: the admin and Library pages (`admin.css`; `library.js` on the new shell)
10. `feat(wrapped)`: Wrapped in the new design, coloured by the year's top cover (`wrapped.js` on the new shell)
11. `refactor(web)`: remove the old stylesheets, themes, Ubuntu fonts, LazyLoad, `statselect.js`, the chart-position and star images, and prototype D
12. `chore(web)`: delete files that were already unused (section 2, point 9)

## 10. Checks for every step

1. `uv run pytest`: everything passes, including `tests/test_pages.py` once step 2 lands.
2. The static checks (section 6): 0 FAIL, and every REFLEX fixed or waived.
3. Cra screenshots of the pages the step touched: light and dark, 1440×900 and 390×844. No sideways scroll at 320px. Test keyboard focus on new controls.
4. Edge data: an artist with no image (Velvet Ultrasound), Korean and Japanese names (윤슬, 夜明けのサイン), an album with no art, a long day (more than 24 frames), an empty today, all-time ranges.
5. **At the end:** run the `--kept` check against the baseline (section 6), open the before-and-after comparison Hallmark writes to `.hallmark/compare.html`, and complete the handoff table from `references/redesign.md`, stating plainly that the render tier never ran.

## 11. Later, not now

These are refinements the owner wants after the main work:

- Keyboard navigation in search results
- Refreshing `screenshot.png` for the README
- A new browser icon to match the wordmark
- Moving the owner's footer links into a setting
