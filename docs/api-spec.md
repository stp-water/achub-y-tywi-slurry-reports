# API specification (Milestone 2 draft, for approval)

This API is the only link between `frontend/` and `backend/`. FastAPI will also publish it as an OpenAPI file at `/api/openapi.json` once built.

## General rules

- **Base URL:** `https://api.<domain>/api` (a setting). HTTPS only.
- **CORS:** only the frontend's own address (setting `FRONTEND_ORIGIN`), with credentials allowed for the admin pages.
- **Data format:** JSON in UTF-8. Times are ISO 8601 in UTC (e.g. `2026-12-03T09:41:00Z`). Coordinates are WGS84 decimal degrees.
- **Admin login:** session cookie `ayt_session` (HttpOnly, Secure, SameSite=Lax). Every admin request that changes something (POST, PUT, PATCH, DELETE) must send the header `X-CSRF-Token`, using the token returned at login.

### Error format (every error)

```json
{
  "error": {
    "code": "LOCATION_REQUIRED",
    "message": "Please add a location: allow location or drop a pin on the map.",
    "field": "location"
  }
}
```

The `message` text comes from the translation file, so the frontend can show it as it is. `field` is only present when one field is at fault.

| HTTP status | `code` | When |
|---|---|---|
| 400 | `VALIDATION_ERROR` | Any field is invalid. `field` names it. |
| 400 | `LOCATION_REQUIRED` | No usable location was sent. |
| 400 | `PHOTO_TYPE_NOT_ALLOWED` | The file's contents are not JPEG, PNG, WebP or HEIC. |
| 400 | `TOO_MANY_PHOTOS` | More photos than `MAX_PHOTOS` (default 3). |
| 413 | `PHOTO_TOO_LARGE` / `REQUEST_TOO_LARGE` | A photo is over `MAX_PHOTO_MB` (default 8), or the whole request is over `MAX_REQUEST_MB` (default 30). |
| 429 | `RATE_LIMITED` | Too many reports or login attempts. Includes a `Retry-After` header. |
| 401 | `NOT_LOGGED_IN` | Admin endpoint called without a valid session. |
| 403 | `CSRF_FAILED` / `ACCOUNT_DISABLED` | |
| 404 | `NOT_FOUND` | |
| 500 | `SERVER_ERROR` | Never contains internal details. |

---

## Public endpoints

### `GET /api/config/public?lang=en`

Returns everything the form needs. The phone caches the response and the frontend contains no text of its own.

```json
{
  "lang": "en",
  "version": "2026-12-03.1",
  "signs": {
    "A": [{"code": "A1", "label": "Water browner than normal"}],
    "B": [{"code": "B1", "label": "Spreading right up to a river, stream or ditch"}]
  },
  "text": {"safety": "…", "track_a_title": "…", "track_b_title": "Spreading concerns: possible breaches, for NRW to assess", "not_slurry_help": "…", "comments_hint": "…", "offline_template": "…", "confirmation": "…", "…": "…"},
  "nrw": {"url": "https://naturalresources.wales/about-us/contact-us/report-an-incident/?lang=en", "hotline": "0300 065 3000", "hours": "24 hours"},
  "privacy_url": null,
  "limits": {"max_photos": 3, "max_photo_mb": 8, "photo_max_edge_px": 1600, "comments_max_chars": 2000}
}
```

`privacy_url` stays `null` until the privacy notice exists. The frontend then shows "Privacy notice: coming soon".

### `POST /api/reports`

Content type `multipart/form-data` with these parts:

| Part | Type | Required | Notes |
|---|---|---|---|
| `report` | JSON string | yes | See below |
| `photos` | file, repeated 0–3 times | no | Shrunk on the phone. The server checks the real file type, removes all metadata and stores the image as JPEG. |

The `report` JSON:

| Field | Type | Required | Rules |
|---|---|---|---|
| `client_submission_id` | UUID | yes | Created on the phone. Sending again with the same id returns the first result, so a retry can never create a duplicate. |
| `location.lat` / `location.lng` | number | **yes** | −90…90 / −180…180 |
| `location.source` | `"gps"` or `"pin"` | yes | |
| `location.accuracy_m` | number | no | From the phone's GPS |
| `site_location.lat/lng` | number | no | Second pin (the spreading site), if it differs |
| `observed_at` | ISO time | no | "When did you see it?". Cannot be more than 10 minutes in the future. |
| `device_time` | ISO time | no | The phone's clock when sending |
| `signs` | array of codes | no | Each must be one of A1–A5 or B1–B7. No repeats. |
| `still_happening` | `"yes"`, `"no"` or `"not_sure"` | no | |
| `comments` | string | no | Up to 2000 characters. Stored as plain text and never shown as HTML. |

**Response `201 Created`** (or `200 OK` for a repeat of the same `client_submission_id`):

```json
{"id": "8f6e…", "reference": "AYT-7K3QX", "message": "Thank you. Your report has been received."}
```

`reference` is a short code people can quote. It contains no personal data.

**What happens after a report is saved:** the report is stored first. Then these run in the background, and none of them can lose the report:

1. Work out the flags (closed period).
2. Add context. Each step is independent, and a failure marks only that field `not_available`:
   - NRW rainfall
   - NRW river level and trend
   - catchment and water body (local data)
   - nearest watercourse (local data)
   - OS grid reference (calculated)
3. Check for a merge group (when switched on).
4. Send the email.

**Rate limit:** `REPORT_RATE_LIMIT`, default 5 per 10 minutes per IP address, counted in memory. IP addresses are not stored with reports.

---

## Admin endpoints (login required)

| Method and path | Purpose | Request | Response |
|---|---|---|---|
| `POST /api/admin/login` | Log in | `{"username","password"}` | `{"username","csrf_token"}` and sets the cookie. Limited to 5 tries per 15 minutes. |
| `POST /api/admin/logout` | Log out | — | `204` |
| `GET /api/admin/me` | Who am I? | — | `{"username","csrf_token"}` |
| `GET /api/admin/reports` | List reports, newest first | Query: `from`, `to` (dates), `sign` (e.g. `B6`, repeatable), `status`, `page`, `page_size` (≤100) | `{"items":[ReportSummary], "total", "page"}` |
| `GET /api/admin/reports/{id}` | One report | — | `ReportDetail` (below) |
| `PATCH /api/admin/reports/{id}` | Change status | `{"status":"new","reviewed" or "ignored"}` | `ReportDetail` |
| `GET /api/admin/photos/{photo_id}` | Photo file | — | `image/jpeg` (login required, never cached publicly) |
| `GET /api/admin/export.csv` | Export for ArcGIS | Same filters as the list | CSV file (columns below) |
| `GET /api/admin/export.geojson` | Export for ArcGIS | Same filters | GeoJSON FeatureCollection |
| `GET /api/admin/summary` | Summary page | Query: `from`, `to`, `status` | See "Summary" below |
| `GET /api/admin/summary.csv` | Summary as a table | Same | CSV file |
| `GET /api/admin/closed-periods` | Read both tables | — | `{"closed_periods":[…], "exemptions":[…]}` |
| `PUT /api/admin/closed-periods` | Replace both tables | Same shape | Same shape, after checking that dates are valid |
| `GET /api/admin/users` | List admins | — | `[{"id","username","is_active","last_login_at"}]` |
| `POST /api/admin/users` | Add an admin | `{"username","password"}` | user |
| `PATCH /api/admin/users/{id}` | Disable, enable or reset password | `{"is_active"?, "password"?}` | user. You cannot disable yourself. |
| `POST /api/admin/me/password` | Change own password | `{"current_password","new_password"}` | `204` |

Passwords must be at least 12 characters. *[Claude judgement; NCSC/OWASP guidance not re-checked this session]*

### `ReportDetail`

```json
{
  "id": "8f6e…", "reference": "AYT-7K3QX", "status": "new",
  "received_at": "2026-12-03T09:41:12Z", "observed_at": "2026-12-03T07:30:00Z",
  "device_time": "2026-12-03T09:41:05Z", "event_time": "2026-12-03T07:30:00Z",
  "location": {"lat": 51.86, "lng": -4.31, "source": "gps", "accuracy_m": 12},
  "site_location": {"lat": 51.861, "lng": -4.305},
  "signs": [{"code": "A1", "label": "…"}, {"code": "B6", "label": "…"}],
  "still_happening": "yes",
  "comments": "…",
  "photos": [{"id": "…", "url": "/api/admin/photos/…", "width": 1600, "height": 1200}],
  "weather": {"status": "ok", "source": "Natural Resources Wales", "gauge_name": "…", "distance_km": 4.2, "window_hours": 24, "rainfall_mm": 6.4, "fetched_at": "…"},
  "river_level": {"status": "ok", "source": "Natural Resources Wales", "station_name": "…", "distance_km": 3.1, "level_m": 1.42, "trend": "rising", "reading_time": "…"},
  "place": {
    "grid_ref": "SN 4512 2034",
    "catchment": {"status": "ok", "operational_catchment": "…", "water_body_id": "GB…", "water_body_name": "…"},
    "watercourse": {"status": "ok", "name": "…", "os_river_id": "…", "distance_m": 35}
  },
  "flags": {"closed_period": {"may_apply": true, "matches": [{"land": "grassland", "soil": "sandy_or_shallow", "from": "09-01", "to": "12-31"}], "exemption": null, "text": "May be in a closed period (depends on land and soil type, which the reporter cannot see)."}},
  "merge_group": {"id": "…", "report_ids": ["…", "…"]}
}
```

`ReportSummary` contains: `id, reference, status, received_at, event_time, lat, lng, sign codes, photo_count, still_happening, weather.status, flags.closed_period.may_apply, merge_group.id`.

### Closed-period flag rule

- Take the event's date in UK time.
- If that date falls in **any** row of the closed-period table, set `may_apply` to true and list every matching row. Periods that cross the new year, such as 15 Oct–15 Jan, are handled.
- If the date also falls in an exemption, include it, e.g. "A temporary exemption applied on this date (reg. 18A): max 30 m³/ha, 3 weeks apart".
- The wording never says "illegal".

### CSV export columns

`id, reference, received_at, observed_at, event_time, latitude, longitude, location_source, accuracy_m, site_latitude, site_longitude, A1, A2, A3, A4, A5, B1, B2, B3, B4, B5, B6, B7, signs, still_happening, comments, rainfall_mm, rain_gauge, weather_status, river_level_m, river_trend, river_station, grid_ref, operational_catchment, water_body_id, water_body_name, watercourse_name, watercourse_distance_m, closed_period_may_apply, merge_group_id, status, photo_count`

Attribution lines are added to the end of the file (CSV) or to the top level (GeoJSON):
- "Contains Natural Resources Wales information © Natural Resources Wales and Database Right." (the wording on the NRW API portal)
- "Contains OS data © Crown copyright and database right." *[Claude: standard OS OpenData wording, to be checked against the OS licence at Milestone 3]*

### Summary (`GET /api/admin/summary`)

```json
{
  "from": "2026-11-01", "to": "2026-12-03", "total_reports": 14, "total_events": 9,
  "by_month": [{"month": "2026-11", "reports": 10, "events": 6}],
  "by_sign": [{"code": "A3", "label": "Slurry smell", "reports": 8}],
  "by_catchment": [{"operational_catchment": "…", "reports": 5}],
  "by_still_happening": {"yes": 6, "no": 3, "not_sure": 2, "not_answered": 3},
  "closed_period_may_apply": 7,
  "weather_available": 12
}
```

- `events` counts merge groups, so repeated reports of the same event count once. Until merging is switched on, `events` equals `reports`.
- Reports with status `ignored` are left out unless `status` is given.

- The sign columns are 1/0, so they can be filtered in ArcGIS.
- Any cell starting with `= + - @` gets an apostrophe in front, so spreadsheets can't run it as a formula.
- `latitude` and `longitude` hold the reporter's location; `site_*` holds the second pin.

### GeoJSON export

A FeatureCollection with one Point per report. Coordinates are in `[longitude, latitude]` order, as RFC 7946 requires *[standard not re-checked this session]*. The properties are the same as the CSV columns.
