"""Keeps the Welsh wording file (translations/cy.json) in step with the English one.

    python -m scripts.welsh_text            # add any new wording as placeholders, then report
    python -m scripts.welsh_text --check    # only report; changes nothing

Only the wording the public sees is in cy.json: the form ("text"), the signs, the
error messages and the map credits. Emails, the admin area, closed-period notes and
exports stay in English (they are read by Achub y Tywi staff), unless that is changed.

Placeholders start with "[CY] " followed by the English text. A translator replaces
the whole string, keeping any {name} parts exactly as they are (for example {max}).
"""
import json
import re
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "translations"
EN_FILE, CY_FILE = DIR / "en.json", DIR / "cy.json"
PUBLIC_SECTIONS = ("text", "signs", "errors", "attribution")
PLACEHOLDER = "[CY] "
VARS = re.compile(r"\{[a-z_]+\}")

CY_NOTE = (
    "Welsh wording for the public form. Every string starting with \"[CY] \" is a "
    "placeholder still to be translated: replace the whole string with the Welsh. "
    "Keep {name} parts unchanged. Keep each sign's \"code\" unchanged. "
    "\"lang_switch\" is the name of the OTHER language (already filled in). "
    "Check progress with: python -m scripts.welsh_text --check"
)
# Filled in already: the name of the other language on the switch button, and the
# organisation's name, which is the same in both languages.
FIXED = {("text", "lang_switch"): "English", ("text", "org_name"): "Achub y Tywi"}


def _merge(en, cy, path=()):
    """English structure, Welsh values where they exist, placeholders elsewhere."""
    if isinstance(en, dict):
        cy = cy if isinstance(cy, dict) else {}
        return {k: _merge(v, cy.get(k), path + (k,)) for k, v in en.items()}
    if isinstance(en, list):
        cy = cy if isinstance(cy, list) else []
        if all(isinstance(x, dict) and "code" in x for x in en):  # signs: match by code, not position
            by_code = {x.get("code"): x for x in cy if isinstance(x, dict)}
            return [_merge(x, by_code.get(x["code"]), path) for x in en]
        return [_merge(x, cy[i] if i < len(cy) else None, path) for i, x in enumerate(en)]
    if path[-1:] == ("code",):
        return en
    if path in FIXED:
        return FIXED[path]
    if isinstance(cy, str) and cy.strip():
        return cy
    return PLACEHOLDER + en


def build(en: dict, cy: dict) -> dict:
    out = {"_note": CY_NOTE}
    for section in PUBLIC_SECTIONS:
        out[section] = _merge(en[section], cy.get(section), (section,))
    return out


def _strings(node, path=()):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _strings(v, path + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _strings(v, path + (str(v.get("code", i)) if isinstance(v, dict) else str(i),))
    elif isinstance(node, str) and path[-1:] != ("code",):
        yield ".".join(path), node


def report(en: dict, cy: dict) -> tuple[int, int, list[str]]:
    """(translated, still placeholders, problems)."""
    en_strings = dict(_strings({s: en[s] for s in PUBLIC_SECTIONS}))
    done = todo = 0
    problems = []
    for key, value in _strings({s: cy.get(s, {}) for s in PUBLIC_SECTIONS}):
        if value.startswith(PLACEHOLDER):
            todo += 1
            continue
        done += 1
        if key in en_strings and sorted(VARS.findall(value)) != sorted(VARS.findall(en_strings[key])):
            problems.append(f"{key}: the {{...}} parts differ from the English")
    missing = set(en_strings) - {k for k, _ in _strings({s: cy.get(s, {}) for s in PUBLIC_SECTIONS})}
    problems += [f"{k}: missing (run without --check to add it)" for k in sorted(missing)]
    return done, todo, problems


def main(argv: list[str]) -> int:
    en = json.loads(EN_FILE.read_text(encoding="utf-8"))
    cy = json.loads(CY_FILE.read_text(encoding="utf-8")) if CY_FILE.exists() else {}
    if "--check" not in argv:
        cy = build(en, cy)
        CY_FILE.write_text(json.dumps(cy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    done, todo, problems = report(en, cy)
    print(f"Welsh wording: {done} translated, {todo} still to translate.")
    for p in problems:
        print("PROBLEM:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
