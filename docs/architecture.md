# Architecture and folder structure (Milestone 2 draft)

```
 Phone browser ──HTTPS──▶ report.<domain>   (GitHub Pages: static HTML/CSS/JS)
       │
       └──HTTPS, JSON──▶ api.<domain>/api   (FastAPI on a UK/EU Python host, provider not yet chosen)
                              ├── SQLite database + photo folder (permanent disk, backed up)
                              ├── SMTP ──▶ Achub y Tywi inbox (a test catcher during development)
                              ├── NRW River Levels API (rainfall + river level), read only
                              └── Local reference files: NRW WFD catchments, OS Open Rivers
 Map tiles: tile.openstreetmap.org (only the tiles being viewed; no offline download)
```

## Repository layout

```
achub-y-tywi/
├── frontend/                 # deployed to GitHub Pages
│   ├── index.html            # public report form (+ confirmation and offline-template views)
│   ├── admin/index.html      # admin pages (login, list, detail, settings)
│   ├── css/style.css
│   ├── js/
│   │   ├── config.js         # API base URL only
│   │   ├── api.js            # fetch wrapper, error format
│   │   ├── i18n.js           # loads text from /api/config/public, caches it
│   │   ├── form.js           # form logic, draft saving, retry
│   │   ├── location.js       # GPS + pin
│   │   ├── map.js            # Leaflet set-up
│   │   ├── photos.js         # shrink to 1600 px JPEG (strips metadata)
│   │   └── admin/*.js
│   ├── vendor/leaflet/       # pinned, self-hosted
│   └── README.md
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI app, CORS, error handlers
│   │   ├── settings.py       # reads environment variables
│   │   ├── db.py, models.py, schemas.py
│   │   ├── routes/public.py, routes/admin.py
│   │   └── services/ auth.py, photos.py, flags.py, weather.py, river_level.py,
│   │                 place.py (grid ref, catchment, watercourse), merge.py,
│   │                 email.py, export.py, summary.py, retention.py
│   ├── data/reference/       # catchments.geojson, rivers.geojson (Tywi area)
│   ├── translations/en.json  # all user-facing text; cy.json = Welsh (public form)
│   ├── scripts/create_admin.py, run_retention.py, update_reference_data.py
│   ├── tests/
│   ├── requirements.txt, .env.example, README.md
└── docs/ api-spec.md, data-model.md, architecture.md, decisions-log.md,
          wireframes.html, handover-guide.md (Milestone 6)
```

## How a report is kept safe when the signal is weak

1. Every change to the form is saved on the phone (`localStorage`), photos included as shrunk JPEGs where space allows.
2. On "Send", the phone creates a `client_submission_id`.
3. If sending fails, the form stays filled in and shows "Not sent. Your report is saved on this phone. Try again". Sending again with the same id cannot create a duplicate.
4. The draft is deleted only after the server confirms it received the report.

Photos are shrunk on the phone with a canvas, which removes the photo's metadata. The server also removes metadata as a second safeguard. Removing GPS from photos is the user's decision (T8).

Reported location: if the phone gives a location, it is used, with its accuracy shown. If location is refused, the reporter must drop a pin, and the Send button explains why. Browsers allow location only on HTTPS pages or on `localhost` during development (W3C Geolocation API, prompt §5).
