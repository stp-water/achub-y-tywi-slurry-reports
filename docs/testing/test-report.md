# Milestone 5 test report: Achub y Tywi slurry-reporting webpage

Date: 3 December 2026 (corrected 7 December 2026, see section 6). Tested on a cloud test computer, not on real phones.

**Evidence labels used below**
- **[Measured]**: a result from a test run on this computer. The raw output is saved in this folder.
- **[Source]**: a fact from an official or primary source, which is named.
- **[Claude]**: Claude's own judgement or estimate, with no source behind it.

## 1. Summary

| Area | Result |
|---|---|
| Backend automated tests | **92 passed, 0 failed** [Measured] (`backend-pytest.txt`) |
| Browser tests from Milestone 4 (repeated to check nothing broke) | **13 passed, 0 failed** [Measured] (`e2e-m4-regression.txt`) |
| New Milestone 5 browser tests | **12 passed, 0 failed** [Measured] (`e2e-m5-main.txt`, `e2e-m5-spam.txt`) |
| Known vulnerabilities in the backend's Python libraries | **0** after upgrading; 70+ before [Measured] (`security-scans.txt`) |
| Code security scan (Bandit) | **0 issues** after two small fixes [Measured] |
| Test data sent to NRW or real inboxes | **None** [Measured] (section 6) |
| Problems found and fixed in this milestone | 7 (section 3) |
| Still to do on real phones | Checklist in `real-device-test-plan.md` |

## 2. What could not be tested here

The test computer has no real phones, no GPS, no outdoor weak signal and no Safari.
- "Pixel 7" and "iPhone 13" tests use **Chromium with those phones' screen sizes**. This is not real Safari. Safari and iOS can behave differently: photo picking, HEIC photos, location prompts and storage limits.
- Weak signal was **simulated** using Chrome DevTools' "Slow 3G" preset. A real weak signal also drops out, and that can only be tested outdoors.
- The axe-core checker class of tool found 57.38% of issues in Deque's sample of about 13,000 pages, so it misses many [Source: Deque, "The Automated Accessibility Coverage Report", deque.com/automated-accessibility-coverage-report]. A person using a screen reader (VoiceOver, TalkBack) still needs to try it.

These are covered by the volunteer checklist in `real-device-test-plan.md`.

## 3. Problems found and fixed

| # | Problem | Fix | Proof it is fixed |
|---|---|---|---|
| 1 | **Known security flaws in 5 backend libraries**: python-multipart (6), Pillow (60+), pillow-heif (1), Starlette (7), pytest (1). The Starlette and python-multipart flaws include denial of service through crafted uploads. [Source: pip-audit 2.7.3 using the PyPI/OSV advisory database] | Upgraded to fixed versions: FastAPI 0.165.0, Starlette 1.10.0, python-multipart 0.0.34, Pillow 13.0.0, pillow-heif 1.9.0, pytest 9.2.0 and others. Pinned in `requirements.txt`. | pip-audit: "No known vulnerabilities found". All tests still pass. [Measured] |
| 2 | **Keyboard users could not set a location without GPS.** The pin could only be placed by tapping the map. This fails WCAG 2.1.1 Keyboard (Level A) [Source: W3C WCAG 2.2]. | New **"Put pin at map centre"** button plus a crosshair. The map moves with the arrow keys (Leaflet `keyboard` option, on by default) [Source: Leaflet 1.9 reference]. | Keyboard-only test passes: Tab to map, arrow keys, button, tick a sign with Space, send. [Measured] |
| 3 | **The orange spreading-site pin could only be moved by dragging.** This fails WCAG 2.2 criterion 2.5.7 Dragging Movements (AA) [Source: W3C WCAG 2.2]. | New **"Put orange pin at map centre"** button. | Same keyboard test, plus axe WCAG 2.2 AA with no violations. [Measured] |
| 4 | **A quick double-tap on Send fired two uploads.** The server would still store only one, because of the shared submission ID. | The button is locked the moment it is pressed. | Double-tap test: exactly 1 upload. [Measured] |
| 5 | **Weak signal, repeat visits:** the page waited (up to 15 s) for fresh wording from the server even when the phone had a saved copy. | Use the saved copy at once and refresh it quietly ("stale-while-revalidate") [Source: web.dev, The Offline Cookbook]. If an old saved copy lacks newer wording, the page waits for a fresh one. Script files are now fetched together (`modulepreload`) [Source: HTML Living Standard]. API replies are compressed (gzip). | Repeat visit on Slow 3G: form usable in **2.1 s**. [Measured] |
| 6 | **"Pixel bomb" photos:** a tiny file that expands to tens of millions of pixels was only warned about by Pillow between 60 and 120 million pixels, using server memory. | Anything over 60 million pixels is refused with "A photo is too large". Phone cameras of up to about 48 megapixels are still accepted. [Claude: typical top phone resolution] | Test with an 81-million-pixel PNG: refused, nothing saved. [Measured] |
| 7 | **Uploads without a stated size ("chunked") could skip the 30 MB limit.** | Refused with a clear message. Browsers state the size when sending a form with photos [Claude, confirmed for Chromium by the tests passing]. | Test passes. [Measured] |

Bandit also flagged two items in the reference-data update script, which is run by hand and never by the public. The script now only downloads `https://` addresses, and checks table and column names before use. [Measured: Bandit 0 issues]

## 4. Results by test area (Section 10 of the build prompt)

### 4.1 Weak signal (simulated "Slow 3G": 50 KB/s each way, 2 s latency setting) [Source for preset: Chrome DevTools source, `front_end/core/sdk/NetworkManager.ts`]
The frontend was served with GitHub Pages' real caching and compression (checked on pages.github.com: `cache-control: max-age=600`, `content-encoding: gzip`).

| Step | Time [Measured] |
|---|---|
| First visit, form ready to use | 9.4 s |
| Repeat visit, form ready to use | 2.1 s |
| Shrinking a 2.6 MB, 12-megapixel photo on the phone | 0.2 s (on a fast computer; real phones will be slower [Claude]) |
| Sending a report with one photo | 4.0 s |
| Upload size after shrinking (from 2.6 MB) | 92 KB. The test photo is smooth, so real photos may be 200–500 KB [Claude estimate] |

Most of the first-visit time is waiting for round trips: page, then files, then the API. Shortening this would need a more complex setup, so this was left as-is to keep things simple. [Claude]

Already covered in Milestone 4 and re-run here: no signal at all. The report and photos are kept on the phone, restored after reopening, and sent once on "Try again" with no duplicate. New: a server error (503) also keeps the report and "Try again" works.

### 4.2 Location
- GPS location and accuracy shown ("about 12 m accurate"): pass. [Measured, simulated GPS]
- Location refused, so the pin must be placed by tap or the centre button: pass. [Measured]
- **GPS vs pin accuracy outdoors cannot be measured here.** It is in the real-phone checklist.

### 4.3 Photos
| Case | Result [Measured] |
|---|---|
| 12-megapixel JPEG with GPS metadata | Shrunk to 1600 px. **Metadata removed on the phone before sending**, checked in the actual upload. |
| iPhone HEIC photo (Chrome cannot read it, so it is sent unshrunk) | Accepted; the server converts it to a 1600 px JPEG |
| Three 2.6 MB unshrunk photos at once | Accepted |
| One photo over 8 MB | Refused: "A photo is too large. Please use a smaller photo." |
| Half-uploaded (cut-off) photo | Refused, nothing saved |
| A PDF chosen instead of a photo | Clear message; after removing it the report sends |
| Photo saved sideways with a rotation tag | Stored the right way up |

### 4.4 Spam limit
With the real default setting (5 reports per 10 minutes from one connection), the 6th report is refused. The phone shows: "Too many attempts. Please wait a few minutes and try again." [Measured]

**Deployment note:** the hosting provider's proxy must be listed in `FORWARDED_ALLOW_IPS`. Otherwise every member of the public appears to come from the proxy and shares one limit. [Source: uvicorn documentation, `docs/settings.md`, "--forwarded-allow-ips"]. This goes into the Milestone 6 deployment guide.

### 4.5 Accessibility
- axe-core 4.10.2, WCAG 2.0/2.1/2.2 A and AA rules, on the form, error state, confirmation, offline template, all admin pages, and the form with both pins: **0 violations**. [Measured]
- Keyboard only, with location refused: the report can be completed. [Measured]
- 320 px wide (WCAG 1.4.10 Reflow): no sideways scrolling on the form, template or confirmation. [Measured]
- Visible focus outline on controls. [Measured]
- Screen readers (VoiceOver, TalkBack): **not tested**. They are in the checklist.

### 4.6 Security
| Check | Result |
|---|---|
| Script or HTML typed into a report and opened by an admin | Shown as plain text; the script did not run [Measured] |
| Page security policy blocks injected scripts | Pass (Milestone 4 test, re-run) [Measured] |
| SQL-injection-style text in admin filters | Refused (400); data intact [Measured] |
| Photo addresses cannot reach other files | 404 [Measured] |
| Admin data readable from another website (CORS) | No [Measured] |
| Admin login: wrong passwords limited, CSRF token required, Secure/HttpOnly cookie | Pass (Milestone 3 tests) [Measured] |
| Spreadsheet formula injection in CSV export | Blocked (Milestone 3 test) [Measured] |
| Leaflet 1.9.4 known vulnerabilities | None listed in OSV (osv.dev); query checked against a known-vulnerable package [Measured] |

## 5. Test data
- Every test report's comments start with "TEST DATA" where a comment is used.
- Test databases and photos were kept in temporary folders outside the project.

## 6. Confirmation: no test data reached NRW or real inboxes [Measured]
- **Email:** all 57 test-report emails went to `test-inbox@example.org` and were caught by a mail catcher on this computer. `example.org` is reserved for examples and cannot be a real inbox [Source: IETF RFC 2606]. Outside production settings, the backend refuses any mail server that is not on this computer (automated test).
- **NRW:** no NRW API key is set and the NRW features are off. The API log shows **0** outgoing web requests. An automated test checks the default settings never call NRW.
- **Browser:** the only addresses contacted were `localhost:8080` (form) and `localhost:8000` (API). Map tile requests to OpenStreetMap were blocked inside the test browser and never left this computer (re-run on 7 Dec 2026, see the correction below).

> **Correction (7 December 2026).** The first version of this report (3 Dec) said OpenStreetMap's servers "received no test traffic". That was wrong for the Milestone 5 browser tests. The method used then (pointing the tile address at this computer) was bypassed by the test computer's network proxy, so map tile images *were* downloaded from OpenStreetMap during those runs. Tile requests only ask for map pictures of the Llandeilo area; **no report data was sent to OpenStreetMap**. The Milestone 4 tests were not affected, because they used a different method that works. The Milestone 5 tests now give the browser a non-existent proxy for every outside address, so nothing outside this computer can be fetched. Both Milestone 5 runs were repeated this way: 12 passed, 0 failed, same timings, and the audit shows `tile.openstreetmap.org: blocked`. [Measured]
- Nothing was sent to the "Report an incident" NRW web form or the hotline. The tests only check that the link and number are shown.

## 7. Open items before launch (unchanged; not decided here)
- Section 9 items 1–3: data controller, retention and privacy notice/DPIA. **These block public launch.**
- Real-phone testing (checklist provided).
- NRW API key (only if rainfall and river-level data are wanted).
- Backend hosting choice, then the deployment settings `API_BASE`, CSP address and `FORWARDED_ALLOW_IPS`.

## 8. How to repeat these tests
```
cd backend && .venv/bin/python -m pytest -q
cd frontend && python3 tests/serve_like_pages.py . 600          # frontend like GitHub Pages
node tests/e2e.cjs <photo.jpg> <axe.min.js> <out-dir>
node tests/e2e-m5.cjs main <12mp.jpg> <photo.heic> <file.pdf> <axe.min.js> <out-dir>
node tests/e2e-m5.cjs spam <out-dir>    # API started without REPORT_RATE_LIMIT (real default)
```
