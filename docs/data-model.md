# Data model (Milestone 2 draft)

SQLite through SQLAlchemy. Times are stored in UTC.

## `reports`

| Column | Type | Notes |
|---|---|---|
| id | UUID (text) | Primary key |
| reference | text, unique | e.g. `AYT-7K3QX` |
| client_submission_id | UUID, unique | Stops duplicate reports when someone presses "send" again |
| received_at | datetime | Set by the server |
| observed_at | datetime, nullable | "When did you see it?" |
| device_time | datetime, nullable | The phone's clock |
| event_time | datetime | `observed_at` if given, otherwise `received_at`. Used for flags, weather and merging. |
| lat, lng | float | Required |
| location_source | `gps` / `pin` | |
| accuracy_m | float, nullable | |
| site_lat, site_lng | float, nullable | Second pin |
| still_happening | `yes` / `no` / `not_sure`, nullable | |
| comments | text, nullable | Cleared by the retention job (proposal: after 2 years) |
| status | `new` / `reviewed` / `ignored` | Default `new` |
| status_changed_at, status_changed_by | nullable | |
| weather_status | `pending` / `ok` / `not_available` / `expired` | |
| weather_json | JSON, nullable | Gauge, distance, window, rainfall, readings, attribution. Cleared after 1 year (NRW note). |
| river_level_status | `pending` / `ok` / `not_available` / `expired` | |
| river_level_json | JSON, nullable | Station, distance, level, trend, reading time. Cleared after 1 year (NRW note). |
| grid_ref | text, nullable | OS grid reference, worked out locally |
| operational_catchment, water_body_id, water_body_name | text, nullable | From NRW WFD layers (local copy) |
| watercourse_name, os_river_id | text, nullable | From OS Open Rivers (local copy) |
| watercourse_distance_m | float, nullable | |
| place_status | `pending` / `ok` / `not_available` | Covers the local place lookups |
| flags_json | JSON | Closed-period result, worked out when the report arrives (see API spec) |
| merge_group_id | UUID, nullable | |
| email_status | `pending` / `sent` / `failed` | |
| personal_data_cleared_at | datetime, nullable | Set by the retention job |

## `report_signs`

`report_id`, `code` (A1–A5, B1–B7). The pair is unique.

## `photos`

`id`, `report_id`, `file_name` (random, on disk), `width`, `height`, `size_bytes`, `sha256`, `created_at`.

Images are re-saved as JPEG with **all metadata removed**, so no GPS, device model or similar is kept.

## `merge_groups`

`id`, `created_at`. Reports link to a group. Nothing is ever deleted when reports are merged.

## `closed_periods` (editable by admins)

`id`, `land` (`grassland` / `tillage`), `soil` (`sandy_or_shallow` / `other`), `start_md` (`MM-DD`), `end_md` (`MM-DD`), `regulation` (text).

Seeded with the four rows of SI 2021/77 reg. 18. These were checked against legislation.gov.uk on 3 Dec 2026:

| Land | Soil | From | To |
|---|---|---|---|
| Grassland | Sandy or shallow | 09-01 | 12-31 |
| Grassland | All other soils | 10-15 | 01-15 |
| Tillage | Sandy or shallow | 08-01 | 12-31 |
| Tillage | All other soils | 10-01 | 01-31 |

## `exemptions` (editable by admins)

`id`, `year`, `start_date`, `end_date`, `note`.

Seeded with one row: 2026, 2026-10-15 to 2026-11-15. Note: "reg. 18A, SI 2026/121: all soils and crops; max 30 m³/ha at any one time; at least 3 weeks between spreadings; does not apply to poultry manure."

The poultry-manure exception comes from reg. 18A(2), checked on legislation.gov.uk on 3 Dec 2026. It was not in the build prompt.

## Reference data (files, not tables)

Stored in `backend/data/reference/`, cut to the Tywi area to keep them small:

- `catchments.geojson`: NRW WFD operational catchments and river water-body catchments
- `rivers.geojson`: OS Open Rivers watercourse links

A script (`scripts/update_reference_data.py`) rebuilds these files from the official downloads. OS updates Open Rivers every six months (OS product page, checked 3 Dec 2026). The README will give the steps in plain language.

The calculations use the Python libraries `shapely` (point-in-polygon and distance) and `pyproj` (grid reference). Both run locally, with no outside service.

## `admins` and `sessions`

- `admins`: `id`, `username` (unique), `password_hash` (Argon2id), `is_active`, `created_at`, `last_login_at`.
- `sessions`: `token_hash`, `admin_id`, `csrf_token`, `created_at`, `expires_at` (8 hours).

## Settings (environment variables; see `backend/.env.example`)

| Setting | Default | Notes |
|---|---|---|
| `DATABASE_URL` | `sqlite:///data/reports.db` | |
| `PHOTO_DIR` | `data/photos` | |
| `FRONTEND_ORIGIN` | — | |
| `ADMIN_BASE_URL` | — | Used for links in emails |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | — | |
| `REPORT_EMAIL_TO` | — | Must be a test inbox during development |
| `NRW_API_KEY` | — | |
| `WEATHER_ENABLED` | `false` | |
| `WEATHER_WINDOW_HOURS` | 24 | |
| `WEATHER_MAX_GAUGE_KM` | 15 | |
| `RIVER_LEVEL_ENABLED` | `false` | |
| `RIVER_MAX_GAUGE_KM` | 15 | |
| `REFERENCE_DATA_DIR` | `data/reference` | Catchment and river files, cut to the Tywi area |
| `MERGE_ENABLED` | `false` | |
| `MERGE_DISTANCE_M` | 1000 | |
| `MERGE_WINDOW_HOURS` | 24 | |
| `RETENTION_ENABLED` | `false` | |
| `RETENTION_PERSONAL_DAYS` | 730 | |
| `RETENTION_WEATHER_DAYS` | 365 | |
| `MAX_PHOTOS` | 3 | |
| `MAX_PHOTO_MB` | 8 | |
| `MAX_REQUEST_MB` | 30 | |
| `REPORT_RATE_LIMIT` | `5/10minutes` | |
| `LOGIN_RATE_LIMIT` | `5/15minutes` | |
