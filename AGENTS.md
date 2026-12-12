# Working on Maloja

Maloja is a self-hosted music scrobble server: a Python backend (`maloja/`, served with Bottle, data in SQLite) and a server-rendered web frontend (`maloja/web/`: Jinja templates, plain CSS and JavaScript, no build step).

## Before you change anything

| If you're working on | Read first |
|---|---|
| Anything in `maloja/web/` (templates, CSS, JS, images) | [`DESIGN.md`](DESIGN.md), the design language, then [`dev/ui/README.md`](dev/ui/README.md): the decisions behind it, the DOM hooks scripts rely on, a seeded dev server and the checks for UI changes |
| A theme or CSS override for a user's own instance | [`CUSTOM_CSS.md`](CUSTOM_CSS.md). Themes live in the instance's `custom_css` folder, never in `maloja/web/`. |
| Settings | [`settings.md`](settings.md); the definitions are in `maloja/pkg_global/conf.py` |
| The HTTP API | [`API.md`](API.md) |

## Rules for the frontend

- **The design is one system.** Use the tokens in `maloja/web/static/css/tokens.css` for every colour, size, space, radius and duration. Don't add raw values, new fonts or a second accent colour. If the system truly lacks something, change `DESIGN.md` and the tokens on purpose, in the same change.
- **Reuse before you build.** The shared macros in `maloja/web/jinja/snippets/ui.jinja` (covers, the day strip, rank cells, certifications, movement) and the existing objects in `DESIGN.md` cover most needs.
- **Keep the wiring.** Scripts read specific ids, classes and `data-*` attributes; `dev/ui/README.md` lists them. Don't rename or drop one without updating its script in the same change.
- **Links carry state.** Chart kinds, periods and pages are links with the state in the URL, not JavaScript state.
- **Check what you touched** in light and dark, at desktop and phone widths, with no sideways scroll at 320px (`dev/ui/README.md`, "Checks for UI changes").

## Commands

- Python always runs through `uv`: `uv run python …`, `uv run pytest`.
- Tests: `uv run pytest`. `tests/test_pages.py` renders every page logged out and as admin.
- A dev server with fictional data: see `dev/ui/README.md`, "A dev server with seed data". It runs on `127.0.0.1:42110` with metadata lookups off.
