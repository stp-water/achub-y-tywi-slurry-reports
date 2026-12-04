# Deployment and pilot plan (Milestone 6)

## Decisions still needed before deploying

| # | Decision | Status (4 Dec 2026) |
|---|---|---|
| T5 | Backend host | **Open.** Options compared below. |
| 14 | Domain name | **To be bought.** The admin login needs the form and the backend on the same registered domain, e.g. `report.<domain>` and `api.<domain>`. |
| 14 | Budget, deadline, maintainer | **Open** |
| E | How emails are sent: Achub y Tywi's own mailbox, or an email-sending service | **Open.** The pilot can use a test inbox. |
| 9.1–9.3 | Data controller, retention, privacy notice/DPIA | **Open. Blocks public launch** (not the pilot with volunteers sending test reports). |

### Backend host options (from each provider's own pages, checked 4 Dec 2026)

| | Render | Fly.io | PythonAnywhere |
|---|---|---|---|
| Location | Frankfurt, Germany (render.com/docs/regions) | London, UK (fly.io/docs/reference/regions) | "EU-based system" (blog.pythonanywhere.com, 4 Sep 2026 post) |
| Price | $7/month instance (512 MB) + "SSDs for $0.25/GB per month" (render.com/pricing) | $3.69/month (shared-cpu-1x, 512 MB) + volume "$0.15/GB/month" (fly.io/docs/about/pricing) | Developer plan "$10/month" (pythonanywhere.com/pricing) |
| Backups | Disks have "automatic daily snapshots" (render.com/docs/disks) | Volume snapshots "$0.08/GB/month", first 10 GB free (fly.io pricing) | Use the backup script as a scheduled task |
| Caveats | "Adding a disk to a service prevents zero-downtime deploys": a few seconds offline per update | Managed mostly with command-line tools | FastAPI ("ASGI") hosting is "an experimental feature"; "We have not worked out the long-term pricing" (help.pythonanywhere.com/pages/ASGICommandLine) |

*[Claude recommendation]* Render, for its web dashboard, automatic updates from GitHub and daily disk snapshots, which suit a team with no technical staff. Fly.io if a UK location matters more than ease of use.

## Deployment checklist (once decisions are made)

**Backend**
1. Create the service on the chosen host from the GitHub repository (`backend/` folder), with a permanent disk mounted for `data/`.
2. Start command: `uvicorn app.main:create_app --factory --host 0.0.0.0 --port <port the host specifies>`.
3. Set environment variables (see `backend/.env.example`):
   - `APP_ENV=production`, `COOKIE_SECURE=true`
   - `DATABASE_URL`, `PHOTO_DIR`, `BACKUP_DIR` on the permanent disk
   - `FRONTEND_ORIGIN=https://report.<domain>`, `ADMIN_BASE_URL=https://report.<domain>/admin/`
   - `SMTP_*`, `SMTP_FROM`, `REPORT_EMAIL_TO` (**test inbox during the pilot**)
   - `FORWARDED_ALLOW_IPS`: the host's proxy addresses, so the spam limit works per reporter
   - `BACKUP_KEEP_DAYS` once retention is agreed
   - **Secrets** (SMTP password, NRW API key if used): only in the host's settings, never in GitHub
4. Add a daily scheduled job: `python -m scripts.backup`. Later, once retention is agreed, also `python -m scripts.run_retention`.
5. Create the first admin: `python -m scripts.create_admin`.
6. Add the custom domain `api.<domain>` on the host, which provides the HTTPS certificate.

**Frontend**
1. Run `python3 frontend/set_api_address.py https://api.<domain>` and commit.
2. Turn on GitHub Pages for the `frontend/` folder with custom domain `report.<domain>`, and tick "Enforce HTTPS".
3. Add the DNS records the host and GitHub Pages ask for, at the domain registrar.

**Checks after deploying**
- [ ] `https://api.<domain>/api/health` shows `{"ok":true}`
- [ ] The form loads on a phone over HTTPS, and GPS location works (it only works on HTTPS)
- [ ] A TEST DATA report arrives in the test inbox
- [ ] Admin login works, and stays logged in across pages (cookie on the same domain)
- [ ] Backup job ran and a backup folder exists
- [ ] Fill in the **[TO FILL IN]** parts of `docs/handover-guide.md`

## Pilot with Achub y Tywi volunteers

- **Who:** 4–6 volunteers, with at least 2 iPhones and 2 Android phones. *[Claude suggestion]*
- **How long:** 2 weeks, including at least one walk by the river with weak signal. *[Claude suggestion]*
- **Settings:** emails go to a **test inbox**, and every comment starts with **TEST DATA**. Nobody reports to NRW as part of the pilot. Volunteers report real pollution to NRW (0300 065 3000) as normal.
- **What volunteers do:** the real-phone checklist in `docs/testing/real-device-test-plan.md`, plus a few practice reports on their usual walks.
- **What staff do:** the hand-over guide sections 2–6 (log in, review, export to ArcGIS, change the test email address, add a test exemption and remove it again).
- **Feedback:** what was confusing, how long a report took, any errors (with screenshots).
- **After the pilot:** fix issues and record the results in `docs/testing/`. There is no "delete report" button, so the maintainer starts the live site with an empty database (keeping a backup of the pilot one until the pilot report is written).
- **Public launch** only after Section 9 items 1–3 are settled and the privacy notice link is set (`PRIVACY_URL`).
