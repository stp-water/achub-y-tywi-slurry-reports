# Achub y Tywi slurry reports: backend (API)

A Python (FastAPI) service that receives public slurry reports, stores them, adds
context (place, closed-period flag, and NRW rainfall and river level when switched
on), emails Achub y Tywi, and gives administrators reports, exports and a summary.
The API contract is in `../docs/api-spec.md`. Interactive API documentation is
served at `/api/docs` while the server runs.

## Run it on your computer

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env              # then edit .env
set -a; . ./.env; set +a          # load the settings
.venv/bin/python -m scripts.update_reference_data   # once: catchment + river files (~50 MB download)
.venv/bin/python -m scripts.create_admin yourname   # once: first admin account
.venv/bin/uvicorn app.main:create_app --factory --port 8000
```

To see emails while testing, run a local mail catcher on port 1025, for example
`pip install aiosmtpd` and then `python -m aiosmtpd -n -l localhost:1025`. Outside
`APP_ENV=production`, the backend refuses to send email anywhere else, so test
reports cannot reach a real inbox.

## Tests

```bash
.venv/bin/python -m pytest -q
```

The tests never contact NRW, OS or any mail server.

## Regular jobs

| Job | How often | Command |
|---|---|---|
| Clean-up (retention). Does nothing until `RETENTION_ENABLED=true` | Daily | `python -m scripts.run_retention` |
| Refresh catchment and river files | Every 6 months | `python -m scripts.update_reference_data` |

## Switching on NRW rainfall and river level

1. Get a free key at the NRW API portal and subscribe to
   "Open Data - River level, Rainfall and Sea Data API".
2. Set `NRW_API_KEY=...`, `WEATHER_ENABLED=true` and `RIVER_LEVEL_ENABLED=true`.
3. **Before launch:** check a few real reports. The code follows NRW's published
   field list but has not yet been tried with a live key (see `app/services/nrw.py`).

## Data sources and attribution

- NRW River level, Rainfall and Sea Data API, and the NRW WFD catchment layers on
  DataMapWales: Open Government Licence. "Contains Natural Resources Wales
  information © Natural Resources Wales and Database Right. All rights Reserved."
- OS Open Rivers: OS OpenData. "Contains OS data © Crown copyright and database right."

## Before going live: proxy setting

The spam limit counts reports per connection address. If the backend runs behind a hosting
provider's proxy, set `FORWARDED_ALLOW_IPS` to that proxy's addresses; otherwise every
reporter shares one limit. (uvicorn documentation, `--forwarded-allow-ips`.)

## Tests

`.venv/bin/python -m pytest -q` runs 104 tests. Milestone 5 results: `../docs/testing/test-report.md`.

## Welsh

`translations/cy.json` holds the Welsh wording for the public form: everyday lines drafted by Claude
(listed in `_to_check` until a Welsh speaker checks them) and `[CY] ...` placeholders still to translate.
Check progress with `python -m scripts.welsh_text --check`; after changing English wording, run
`python -m scripts.welsh_text` to add new placeholders. See `../docs/welsh-translation-guide.md`.
