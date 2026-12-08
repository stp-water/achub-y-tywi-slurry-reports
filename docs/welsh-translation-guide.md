# Welsh language: guide for the translator and the site maintainer

The website can show the public report form in Welsh (Cymraeg) or English. A **Cymraeg / English**
button sits at the top of the form. **The Welsh wording has not been written yet.** Every Welsh line
is a placeholder that starts with `[CY] ` followed by the English, so it is easy to spot.

No Welsh was written by Claude, apart from two things: the button names the other language ("Cymraeg"
on the English form, "English" on the Welsh one), and "Achub y Tywi", which is the same in both languages.

## What needs translating

| File | What it holds | Number of lines |
|---|---|---|
| `backend/translations/cy.json` | All the form's wording, the signs, error messages and the map credits | 98 placeholders |
| `frontend/js/form.js`, the `BOOT_TEXT` lines near the top | "Loading…" and the "needs a signal" message shown before the wording arrives | 2 placeholders |

Not translated, so they stay in English: the emails to Achub y Tywi, the admin area, the
closed-period notes and the exports. Staff read these. If any of them should be in Welsh, it is a decision for
Achub y Tywi (see `decisions-log.md`, item W2).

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

This prints how many lines are translated and how many are left. It also lists any line where the
`{...}` parts were changed by mistake. The automated tests also fail if this happens.

When English wording is added or changed later, run `python -m scripts.welsh_text` (without
`--check`). It adds the new lines to `cy.json` as placeholders and keeps every finished translation.

## Which language people see

1. The language they last chose with the button (remembered on their phone).
2. Otherwise Welsh, if their phone is set to Welsh.
3. Otherwise the default in `frontend/js/config.js`: `DEFAULT_LANG = "en"`. Changing it to `"cy"`
   makes Welsh the default (decision W1).

## Before launch

- [ ] Welsh text translated and checked by a fluent Welsh speaker
- [ ] `python -m scripts.welsh_text --check` shows 0 still to translate
- [ ] Decisions W1 and W2 made
- [ ] The privacy notice also exists in Welsh, if the Welsh form links to it. Today one `PRIVACY_URL`
      serves both languages.
