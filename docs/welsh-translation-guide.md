# Welsh language: guide for the translator and the site maintainer

The website opens in **English**. People can choose Welsh with the **Cymraeg** button at the top of
the form, and their phone remembers the choice. Welsh is offered because many people around
Llandeilo speak Welsh. It is not a legal duty for Achub y Tywi (Achub y Tywi, 8 Dec 2026).

The Welsh is in two states:

- **Drafted by Claude, to check (78 lines in `cy.json`, plus 2 in `form.js`).** Claude, an AI assistant, drafted the simple, everyday
  wording: buttons, headings, the first three signs and the error messages. **A Welsh speaker must check each
  line.** The names of these lines are listed under `"_to_check"` at the end of `cy.json`. Delete a
  name from that list once its line is checked or corrected. The two `form.js` lines are described below.
- **Placeholders, to translate (20 lines).** These start with `[CY] ` followed by the English. They were left for a
  person because they are legal, safety or technical wording:
  - the safety warning (still a DRAFT in English too)
  - the "Not sure if it's slurry?" guidance
  - signs A4 and A5, and all seven spreading signs B1 to B7 (these follow the law)
  - "Possible breaches, for NRW to assess"
  - the four NRW lines. NRW's Welsh name is *Cyfoeth Naturiol Cymru (CNC)*; decide how to show it.
  - the offline template
  - the three map and data credits. These are licence wording, so use the official Welsh wording if
    the data owners give one. The footer line "Map data © OpenStreetMap contributors" in `index.html`
    is also licence wording and stays as it is unless OpenStreetMap gives a Welsh version.

## What needs translating

| File | What it holds | Number of lines |
|---|---|---|
| `backend/translations/cy.json` | All the form's wording, the signs, error messages and the map credits | 78 to check, 20 to translate |
| `frontend/js/form.js`, the `BOOT_TEXT` lines near the top | "Loading…" and the "needs a signal" message shown before the wording arrives | 2 to check |

Not translated, so they stay in English: the emails to Achub y Tywi, the admin area, the
closed-period notes and the exports. Staff read these. If any of them should be in Welsh, it is a decision for
Achub y Tywi (see `decisions-log.md`, item W2).

Tip for checking: open the preview or the test site, press **Cymraeg**, and read each screen on a phone.
Wording often reads differently in place than in a file.

## Rules for the translator

1. Replace the **whole** string, including the `[CY] ` at the start.
2. Keep anything in curly brackets exactly as it is, for example `{max}`, `{accuracy}`, `{reference}`.
   The website puts a number or a reference there.
3. Do not change any `"code"` value (A1, B3 and so on), or any name to the left of a colon.
4. Lines starting `DRAFT:` are English wording not yet approved by Achub y Tywi. Translate them
   after the English is final, or the translation will need redoing.
5. The legal wording (closed periods) and the NRW instructions must match their official Welsh
   sources. NRW's own incident page has a Welsh version, which the Welsh form already links to:
   naturalresources.wales/about-us/contact-us/report-an-incident/?lang=cy (checked 8 Dec 2026).

## Checking the translation (site maintainer)

```bash
cd backend
python -m scripts.welsh_text --check
```

This prints how many lines are translated, how many of those Claude drafted and are still to check,
and how many are left to translate. It also lists any line where the
`{...}` parts were changed by mistake. The automated tests also fail if this happens.

When English wording is added or changed later, run `python -m scripts.welsh_text` (without
`--check`). It adds the new lines to `cy.json` as placeholders and keeps every finished translation.

## Which language people see

1. The language they last chose with the button (remembered on their phone).
2. Otherwise English, set by `DEFAULT_LANG = "en"` in `frontend/js/config.js` (decision W1). A
   phone set to Welsh still opens in English.

## Before launch

- [ ] The 20 placeholders translated by the student volunteer
- [ ] Every Claude-drafted line checked: the `"_to_check"` list in `cy.json` is empty, and the two
      `BOOT_TEXT` lines in `form.js` are checked
- [ ] `python -m scripts.welsh_text --check` shows 0 still to translate and 0 not yet checked
- [ ] Decision W2 made
- [ ] The privacy notice also exists in Welsh, if the Welsh form links to it. Today one `PRIVACY_URL`
      serves both languages.
