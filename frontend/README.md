# Achub y Tywi slurry reports: frontend

Plain HTML, CSS and JavaScript (no build step, no framework). Two pages:

- `index.html`: the public report form (mobile-first)
- `admin/index.html`: the admin area (login, reports, summary, settings)

All wording comes from the backend's translation file (`backend/translations/en.json`)
through `GET /api/config/public`. The phone keeps the last copy, so repeat visits
work with weak signal.

## Run it on your computer

Start the backend first (see `../backend/README.md`, with
`FRONTEND_ORIGIN=http://localhost:8080` and `COOKIE_SECURE=false`). Then:

```bash
cd frontend
python3 -m http.server 8080
```

Open http://localhost:8080/ for the form and http://localhost:8080/admin/ for the admin area.

## Deploying (GitHub Pages)

1. Run `python3 set_api_address.py https://api.<domain>`. This sets the backend address in
   `js/config.js` and in the security line of `index.html` and `admin/index.html`.
2. Publish the `frontend/` folder with GitHub Pages on a custom domain such as
   `report.<domain>`. The frontend and backend must share the same main domain so
   the admin login cookie works.

## How it works

| Need | How |
|---|---|
| Location required | Phone GPS (HTTPS or localhost only). If refused, the reporter taps the map, or moves it (arrow keys work) and presses "Put pin at map centre". |
| Second location | "Also mark where spreading is" adds an orange pin. |
| Photos | Standard file input (camera or gallery). Shrunk to 1600 px JPEG on the phone, which also drops photo metadata. |
| Weak or no signal | The unsent report, photos included, is kept on the phone (IndexedDB) and restored if the page is reopened. "Try again" re-sends with the same ID, so it is never stored twice. |
| Offline template | Plain text with a Copy button. |
| Map | Leaflet 1.9.4 (self-hosted, `vendor/leaflet`) + OpenStreetMap tiles with attribution. No offline tile download (OSM tile policy). |
| Security | Content-Security-Policy allows scripts only from this site. Server text is always inserted as plain text. |

## Browser tests

`tests/e2e.cjs` runs the form on Pixel 7 and iPhone 13 emulation and the admin area on
desktop. It covers GPS and pin locations, photos, weak signal, the offline template,
and WCAG 2.2 AA checks with axe-core. It needs Playwright with Chromium, axe-core, and
the backend and frontend running locally:

```bash
node tests/e2e.cjs path/to/photo.jpg path/to/axe.min.js ./screenshots
```

Milestone 5 added `tests/e2e-m5.cjs` (weak signal, large and HEIC photos, server errors,
keyboard-only use, 320 px screens, script injection, spam limit, and an audit of every address
contacted). Serve the frontend with `python3 tests/serve_like_pages.py . 600` for realistic
caching. Results are in `../docs/testing/test-report.md`.

`tests/e2e-welsh.cjs` checks the Cymraeg / English switch: the form keeps what was filled in,
reports are sent with `?lang=cy`, the site always opens in English, and the admin area stays English:

```bash
node tests/e2e-welsh.cjs path/to/axe.min.js ./screenshots
```

The language shown first is set by `DEFAULT_LANG` in `js/config.js` (see
`../docs/welsh-translation-guide.md`).

The iPhone run uses Chromium with iPhone screen settings. It is **not** real Safari,
so testing on real phones is still needed (Milestone 5).

## Clickable preview (not the real site)

`preview/` builds a copy of the frontend that runs with a pretend server inside the browser
(`preview/mock-server.js`), so the form and admin pages can be tried without a backend.
Nothing is sent anywhere. Build it with `python3 preview/build_preview.py <seed.js> <out-folder>`,
where `seed.js` holds sample reports made with the real backend. The real website never loads these files.
