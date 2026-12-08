# Decisions log: Achub y Tywi slurry-reporting webpage

Updated: 3 December 2026 (Milestone 2 draft).

Key to the "Basis" column:

- **User**: answered by the user in this project's conversation.
- **Delegated**: the user asked Claude to "choose the most optimal, looking at similar existing models". These are **Claude's proposals**. Each one says what evidence it rests on. Proposals marked *[Claude judgement]* have no source behind them and need human approval.
- **Prompt**: fixed in the build prompt (v. 3 Dec 2026).

## A. Technical decisions

| # | Topic | Decision | Basis |
|---|---|---|---|
| T1 | Backend framework | **FastAPI** (Python). Built-in data validation; generates an OpenAPI file that matches the API contract. | Delegated. *[Claude judgement]* |
| T2 | Map | **Leaflet + OpenStreetMap standard tiles**, with Leaflet self-hosted at a pinned version. | Delegated. OSM tile policy (checked 3 Dec 2026, operations.osmfoundation.org/policies/tiles/) requires "visible licence attribution" and a valid Referer header. It forbids bulk download and "offline use", so the map is **not** offered offline. The offline template is text only, which fits. |
| T3 | Code hosting | Repository on **GitHub**. | User |
| T4 | Frontend hosting | **GitHub Pages** with a custom domain (e.g. `report.<domain>`). | User. GitHub Docs: "GitHub Pages is a static site hosting service that takes HTML, CSS, and JavaScript files…". It cannot run the Python backend. GitHub Docs also say "the visitor's IP address is logged and stored for security purposes". This belongs in the privacy notice. |
| T5 | Backend hosting | **Still open.** It needs a Python host with permanent disk storage, in the UK or EU, on the same registered domain (e.g. `api.<domain>`). Options compared in `deployment-and-pilot-plan.md` (Render, Fly.io, PythonAnywhere). | User said "yes" to a same-domain set-up. 4 Dec 2026: user chose "not decided yet". |
| T6 | Database | **SQLite** through SQLAlchemy. Switching to PostgreSQL later only means changing one setting (`DATABASE_URL`). | User ("no set database for now") + Delegated. *[Claude judgement]* |
| T7 | Email | **SMTP**, configured only by environment variables, so it works with any provider (Achub y Tywi's own mailbox or a mail service). Development uses a local mail catcher (e.g. Mailpit), so test mail can never reach a real inbox. | Delegated. *[Claude judgement]* |
| T8 | Photo location (GPS) data | **Not kept.** All photo metadata (EXIF) is removed: on the phone when the photo is shrunk, and again on the server. The report location is sent separately. | User (G2/G3). **This reverses the earlier team decision in prompt §6.1 ("do not remove photo location data").** |
| T9 | Delayed reports | Optional **"When did you see it?"** field (`observed_at`). Flags, weather lookup and merging all use the *event time* (`observed_at`, or the receipt time if it is blank). | User (G1) |
| T10 | Translation file | **One file per language, held by the backend** (`backend/translations/en.json`) and served through `GET /api/config/public`. The form, emails and exports therefore all use the same wording. The phone keeps the last copy for repeat visits. | Prompt §7 says the backend returns labels; prompt §11 puts the file in `frontend/`. Changed here to keep one source. **Needs approval.** |
| T11 | Login cookies | Session cookie (HttpOnly, Secure, SameSite=Lax) plus a CSRF token header. Works because the frontend and backend sit on the same registered domain. | Delegated. *[Claude judgement]* |
| T12 | Password storage | Argon2id hashing. | *[Claude judgement; OWASP Password Storage Cheat Sheet, not re-checked this session]* |

## B. Section 9 open decisions

| # | Topic | Decision or proposal | Basis |
|---|---|---|---|
| 1 | Data controller | **Proposal: Achub y Tywi**, as the organisation that will run the site after hand-over. Achub y Tywi must confirm. **Blocks public launch.** | Prompt §8 (ICO: "the organisation running the site"). |
| 2 | Retention | **Proposal, built as settings, clean-up switched OFF until approved:** (a) photos and free-text comments deleted after **2 years**; (b) the rest of the report (date, location, sign codes, still-happening answer, flags) kept for long-term statistics; (c) NRW rainfall values removed after **1 year**, leaving only "rainfall data expired". **Blocks public launch.** | ICO storage limitation (checked 3 Dec 2026): "You can keep personal data for longer if you are only keeping it for public interest archiving, scientific or historical research, or statistical purposes" and "erase or anonymise it when you no longer need it". FixMyStreet's privacy page (checked 3 Dec 2026) keeps reports long term for research but removes personal details "after two years of inactivity". The 1-year weather limit follows the NRW metadata note in prompt §6.4. The exact numbers are *[Claude judgement]*. |
| 3 | Privacy notice and DPIA | **Proposal:** Claude drafts templates at Milestone 6; Achub y Tywi, as controller, completes and owns them. **Blocks public launch.** | Prompt §8. |
| 4 | Naming farms or farmers | **Proposal:** not asked for. The comments box shows the hint "Describe what you saw. Please do not name people or farms." There is no technical block; admins can remove names. | Lowers the "criminal offence data" risk (ICO, prompt §8). FixMyStreet similarly warns users to "take care to keep personal information… to the correct fields". |
| 5 | Who reads reports | **Proposal:** one email per report to one shared inbox (a setting); admins mark each report New / Reviewed / Ignored. Weekly summary not built. | Prompt §6.3. *[Claude judgement]* |
| 6 | Sign wording and West Wales Rivers Trust permission | Draft wording kept. **Action for the team:** ask West Wales Rivers Trust for permission to reuse the wording. Claude cannot decide this. | Prompt §4 |
| 7 | B6 closed period | **Automatic date flag** (plus the tick box). | User |
| 8 | Severity scale | **None.** | Delegated. Prompt §9: "No official scale exists". The NRW incident page (checked 3 Dec 2026) asks only what, where, when, whether still happening and photos; NRW does the prioritising itself. |
| 9 | Safety message | **Draft (needs approval):** "Your safety comes first. Stay on public paths and roads. Do not enter fields, water or farmyards, and do not approach or confront anyone. Take photos only from a safe place." | Draft based on prompt §5 meeting notes ("record the event and not intervene"). Wording is *[Claude judgement]*. |
| 10 | Weather source | **NRW rain gauges** (nearest gauge, rainfall in the **24 hours** before the event time, gauge within **15 km**, all three as settings). | Prompt §6.4. The window and distance are *[Claude judgement]*. NRW API endpoints have **not** been checked yet; this happens at Milestone 3 with an API key. |
| 11 | Same-event rule | **Proposal:** reports within **1 km** and **24 hours** of each other (by event time) join the same group. Both are settings. Merging is **off** until approved. Reports are never deleted. | *[Claude judgement]* |
| 12 | Blurring | **Not built.** Only logged-in admins can see photos, and photos are never put in exports. Revisit if reports are ever shown publicly. | Prompt §6.6 |
| 13 | Coverage tab | Later. Unchanged. | Prompt §2 |
| 14 | Domain, budget, deadline, maintainer | **Domain: to be bought** (user, 4 Dec 2026). Budget, deadline, maintainer: open. Email sending method: open ("not sure yet"); the pilot uses a test inbox. | User |
| G7 | Closed-period editing | **Proposal:** admins can edit **both** the closed-period table and the exemptions table. | Matches `PUT /api/admin/closed-periods` in prompt §7 |
| G8 | Admin status field | **New / Reviewed / Ignored**. | User |
| G11 | Login options | **Proposal (option 1, below).** Each admin has their own username and password. Any admin can add or disable admins and reset their passwords in the admin area. The first admin is created once with a script. | User asked for "log in options". See the table below. |
| G10 | Photos in exports | **No photo links**; only `photo_count`. | *[Claude judgement]*: links would not open outside the admin area. |
| G12 | No GPS and the map won't load | The offline template is the fallback. | *[Claude judgement]* |

## C. Extra report data and summary (decided 3 Dec 2026)

| # | Topic | Decision | Basis |
|---|---|---|---|
| E1 | River level | **Yes.** Nearest NRW river-level gauge: the level at the event time and the trend (rising, falling or steady). Setting `RIVER_MAX_GAUGE_KM` (default 15). Deleted after 1 year, like rainfall. | User. NRW's river levels service lists "River", "Rainfall" and "Tidal" stations. The NRW API portal says its data is free under the Open Government Licence (both checked 3 Dec 2026). Exact API endpoints to be confirmed at Milestone 3. |
| E2 | Catchment / water body | **Yes.** WFD operational catchment and river water-body catchment, from NRW layers on DataMapWales, loaded once into the backend. | User. Layers found on DataMapWales on 3 Dec 2026. **Licence still to be confirmed for each layer before use.** |
| E3 | Nearest watercourse | **Yes.** Name, OS river ID and distance, from OS Open Rivers ("Free to use for everyone", checked 3 Dec 2026), loaded once. | User |
| E4 | OS grid reference | **Yes.** Worked out locally from latitude and longitude. | User |
| E5 | Tier 2 (Achub y Tywi monitoring sites; temperature, wind and snow; phosphorus-sensitive SAC) | **Not now**, to keep things simple. The design leaves room to add them later. | User |
| E6 | Admin summary page | **Yes.** Report counts by month, sign, sub-catchment and still-happening answer, over a date range, with CSV download. No maps, so it stays separate from the out-of-scope heat map and coverage tab. | User |

### Welsh language (8 Dec 2026)

The user confirmed a Welsh version is wanted: Llandeilo, the nearby town, is mostly Welsh-speaking. Built: the switch, 80 lines drafted by Claude (78 in cy.json, 2 in form.js) to be checked, and 20 placeholders (see `welsh-translation-guide.md`).

| # | Decision | Options | Status |
|---|---|---|---|
| W1 | Language the site opens in | (a) English; (b) Welsh; (c) follow the phone's language | **Decided: (a) English for everyone**, with a Cymraeg button; the choice is remembered on the phone. User, 8 Dec 2026 |
| W2 | What else is in Welsh | (a) the public form only (as built); (b) also the admin area; (c) also the emails and exports | **Open** |
| W3 | Who translates | A professional translator, or a fluent volunteer plus a check | **Decided: a student volunteer** translates the 20 legal, safety and technical lines and checks Claude's drafts. User, 8 Dec 2026 |
| W4 | Is offering Welsh a legal duty for Achub y Tywi? | | **No**, it is a nice-to-have (user, 8 Dec 2026). Not checked by Claude against an official source. |

### Milestone 3 findings (3 Dec 2026)

- **NRW API confirmed:** "Open Data - River level, Rainfall and Sea Data API" (`rivers-and-seas/v1`), with the endpoints `StationData/byLocation` and `StationData/historical`. A subscription key is required (a call without one returned 401). No key was supplied, so the code is tested against simulated responses only and switched off by default.
- **Catchment layers:** both NRW layers are under the Open Government Licence. This was confirmed on their DataMapWales pages, which also give the attribution text.
- **Water bodies:** these come from **Cycle 1** river water-body catchments (`NRW_WFD_RIVERCATCHMENT_C1`). I found no Cycle 2 river water-body polygon layer on DataMapWales; operational catchments are Cycle 2.
- **Reference area:** the reference files cover the Tywi operational catchment (C060009) plus 5 km.

Each lookup (E1–E4 and rainfall) runs on its own after the report is saved. If one fails, only that field is marked "not available".

### Login options (G11)

| Option | How it works | Pros | Cons |
|---|---|---|---|
| **1. Username + password, admins manage each other (proposed)** | Each person has an account. Admins reset each other's passwords. | No extra services. Nothing for a technician to do after set-up. | If every admin forgets their password at once, someone has to run a script. |
| 2. Option 1 + "forgot password" email link | Adds an emailed reset link. | People can reset on their own. | One more email flow to secure and test. |
| 3. "Sign in with Google/Microsoft" | Uses existing accounts. | No passwords to store. | An app has to be registered with Google or Microsoft; more moving parts. |
