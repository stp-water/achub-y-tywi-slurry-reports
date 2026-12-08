# Hand-over guide: Achub y Tywi slurry reports

This guide is for the people at Achub y Tywi who look after the reporting website. No technical knowledge is needed.

> **[TO FILL IN]** marks details that depend on choices not yet made (web host, domain, email). They will be completed at deployment.

| | |
|---|---|
| Public report form | **[TO FILL IN]** e.g. `https://report.<domain>` |
| Admin area | **[TO FILL IN]** e.g. `https://report.<domain>/admin/` |
| Backend health check | **[TO FILL IN]** e.g. `https://api.<domain>/api/health` |
| Web host and login | **[TO FILL IN]** (host name, who holds the account) |
| Code | https://github.com/stp-water/achub-y-tywi-slurry-reports |
| Person who maintains the site | **[TO FILL IN]** (name and contact) |

---

## 1. How it works, in one minute

1. A member of the public opens the report form on their phone, marks the place, ticks what they saw, and can add photos.
2. The report is saved and **emailed to Achub y Tywi**. The email includes the place, the river and catchment name, and whether it falls in a closed period for spreading.
3. Achub y Tywi staff log in to the **admin area** to review reports, see a summary, and export them for maps (ArcGIS).

The form can be used in **Welsh or English** (the Cymraeg / English button at the top). The admin area and the emails are in English.

The website **does not send anything to Natural Resources Wales (NRW)**. The form tells people to report incidents to NRW themselves (hotline 0300 065 3000).

---

## 2. Logging in

1. Open the admin area **[TO FILL IN: address]**.
2. Enter your **Username** and **Password**, then press **Log in**.
3. When you've finished, press **Log out**, especially on a shared computer.

- After 5 wrong passwords, logging in is paused for 15 minutes. Wait and try again.
- You are logged out automatically after 8 hours.
- **Forgotten password:** ask another admin to open **Settings**, type a new password next to your name, and press **Reset password**. If you are the only admin, contact the site maintainer.
- **Change your own password:** **Settings → Change my password**. Passwords need at least 12 characters.

### Adding or removing an admin
**Settings → Add admin**: enter a username and a password (at least 12 characters), then give them to the person privately.
To stop someone's access, press **Disable** next to their name. You cannot disable your own account.

---

## 3. Everyday use

- **Reports** shows the newest reports first. Use **From**, **To**, the sign boxes and **Status**, then **Apply**, to filter.
- Open a report to see the map, photos, the closed-period flag, and the river and catchment.
- Set the **Status** of each report:
  - **New**: not looked at yet
  - **Reviewed**: checked
  - **Ignored**: test, duplicate or not relevant. Ignored reports are left out of the summary.
- **Summary** shows the totals for a date range.

---

## 4. Exporting reports to ArcGIS

1. In **Reports**, set the filters you want, for example a date range.
2. Press **Export GeoJSON**. A file called `reports.geojson` is downloaded. It holds the report locations and details, using the standard GPS coordinate system (WGS 84).
   **Export CSV** gives the same reports as a spreadsheet.
3. In **ArcGIS Online**, Esri's documentation says you can:
   - "Add a GeoJSON file as an item", and
   - "Publish a hosted feature layer from a GeoJSON file", or
   - "Add a GeoJSON file as a layer to Map Viewer".

   (Source: Esri, *GeoJSON | ArcGIS Online*, doc.arcgis.com/en/arcgis-online/reference/geojson.htm. Esri's menus change from time to time, so follow that page for the current clicks.)

The export file has the exact locations and times of reports, and the reporters' free-text comments, which may contain personal details. It shows how many photos each report has, but not the photos themselves (view those in the admin area). Store and share it carefully.

---

## 5. Changing the email address that receives reports

The address is one setting on the web host called **`REPORT_EMAIL_TO`**.

1. Log in to the web host **[TO FILL IN: host name and address]**.
2. Open the backend service, then its **environment variables** (sometimes called "Environment" or "Config vars") **[TO FILL IN: exact place]**.
3. Change `REPORT_EMAIL_TO` to the new address and save. A shared inbox is best, so reports don't depend on one person.
4. The host restarts the backend (about a minute). **[TO FILL IN: whether a manual restart is needed]**
5. Send one test report marked **TEST DATA** and check it arrives. Then set that test report to **Ignored**.

Only change the other email settings (those starting `SMTP_`) together with the site maintainer.

---

## 6. Closed periods and exemptions

Every report is checked against the **closed periods** for spreading slurry. These come from regulation 18 of the Water Resources (Control of Agricultural Pollution) (Wales) Regulations 2021 (legislation.gov.uk). They are already entered; **only change them if the law changes**.

**Exemptions** are periods when the closed-period rules are relaxed, such as the 15 October to 15 November 2026 period set by SI 2026/121 (regulation 18A).

To add or change an exemption:
1. **Settings → Exemptions**.
2. Press **Add row**. Enter the **Year**, **From** and **To** dates, and a **Note** saying where it comes from (e.g. the SI number).
3. Press **Save**. "Saved." confirms it.

Changes only affect **new** reports. Reports already received keep the flag they were given.

Only enter rules from an official source (legislation.gov.uk or Welsh Government / NRW announcements). Write the source in the **Note**.

---

## 7. If the site is down

1. **Check whether it's only you:** try another device, or mobile data instead of Wi-Fi.
2. **Check the backend:** open the health-check address **[TO FILL IN]**. If it shows `{"ok":true}`, the backend is running.
3. **Check the host's status page** for a known outage **[TO FILL IN: link]**.
4. **Contact the site maintainer** **[TO FILL IN]** and say what you saw, when, and any message on the screen.
5. While it's down:
   - Reports can't be lost from phones that already filled in the form, because unsent reports stay on the phone and can be sent later.
   - The form's **offline template** lets people copy a text report and send it another way.
   - Anyone seeing pollution should still phone **NRW: 0300 065 3000**.

**Reports arriving but no emails?** The email settings or mailbox may have a problem. Reports are still saved: log in to the admin area to see them, and contact the maintainer.

---

## 8. Backups

- A backup of all reports and photos is made **every day** (`python -m scripts.backup`, scheduled on the host). **[TO FILL IN: schedule and where backups are stored]**
- Backups older than **`BACKUP_KEEP_DAYS`** days are deleted automatically. Backups contain personal data, so this number must follow the agreed retention period. *(Retention is still to be decided: Section 9 item 2.)*
- **[TO FILL IN]** the host's own disk snapshots, if any.

### Restoring a backup (site maintainer)
1. Stop the backend on the host.
2. Choose the backup folder, e.g. `data/backups/backup-20261204-030000/`.
3. Replace `data/reports.db` with that folder's `reports.db`.
4. Unzip that folder's `photos.zip` into `data/photos/`.
5. Start the backend. Open the admin area and check the latest reports are there.

Reports sent after the backup was made are not in it.

---

## 9. Regular jobs

| When | Job | Who |
|---|---|---|
| Weekly | Look through new reports and set a status | Achub y Tywi staff |
| Each autumn | Check for new or changed closed-period exemptions from official sources (section 6) | Achub y Tywi staff |
| Every 6 months | Update the river and catchment map data: `python -m scripts.update_reference_data` (OS Open Rivers updates every six months) | Site maintainer |
| Every few months | Update software libraries and re-run the tests (`backend/README.md`) | Site maintainer |
| Yearly | Check the admin list and disable people who have left | Achub y Tywi staff |
| Once retention is agreed | Turn on automatic clean-up of old personal data (`RETENTION_ENABLED`) | Site maintainer |
