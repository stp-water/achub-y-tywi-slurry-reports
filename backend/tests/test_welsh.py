"""Welsh language support. Everyday wording was drafted by Claude (listed in "_to_check");
legal, safety and technical lines are still placeholders ("[CY] ..."). These tests check
the plumbing, not the quality of the Welsh."""
import json

from app.i18n import load
from scripts import welsh_text
from tests.conftest import report_json

EN = json.loads(welsh_text.EN_FILE.read_text(encoding="utf-8"))
CY = json.loads(welsh_text.CY_FILE.read_text(encoding="utf-8"))


def post(client, data=None, lang="cy"):
    return client.post(f"/api/reports?lang={lang}", data={"report": json.dumps(data or report_json())})


def test_welsh_file_is_in_step_with_english():
    # Fails if English wording was added without running: python -m scripts.welsh_text
    assert welsh_text.build(EN, CY) == CY
    done, todo, problems = welsh_text.report(EN, CY)
    assert problems == []
    assert done + todo > 90


def test_welsh_keeps_sign_codes_and_name():
    for track in ("A", "B"):
        assert [s["code"] for s in CY["signs"][track]] == [s["code"] for s in EN["signs"][track]]
    assert CY["text"]["org_name"] == "Achub y Tywi"
    assert CY["text"]["lang_switch"] == "English" and EN["text"]["lang_switch"] == "Cymraeg"


def test_translated_text_must_keep_placeholders():
    cy = json.loads(json.dumps(CY))
    cy["text"]["photos_hint"] = "Hyd at dri llun"  # {max} dropped: should be reported
    _, _, problems = welsh_text.report(EN, cy)
    assert any(p.startswith("text.photos_hint") for p in problems)


def test_welsh_config(client):
    body = client.get("/api/config/public?lang=cy").json()
    assert body["lang"] == "cy"
    assert body["text"]["site_title"] == CY["text"]["site_title"] != EN["text"]["site_title"]
    assert body["signs"]["A"][0]["code"] == "A1"
    assert body["nrw"]["url"].endswith("?lang=cy") and body["nrw"]["hotline"] == "0300 065 3000"
    # Admin wording is not in cy.json, so it falls back to English
    assert body["admin"] == EN["admin"]
    en = client.get("/api/config/public?lang=en").json()
    assert en["nrw"]["url"].endswith("?lang=en") and en["text"]["site_title"] == EN["text"]["site_title"]


def test_welsh_errors_and_confirmation(client, email):
    data = report_json()
    del data["location"]
    r = post(client, data)
    assert r.status_code == 400 and r.json()["error"]["code"] == "LOCATION_REQUIRED"
    assert r.json()["error"]["message"] == CY["errors"]["LOCATION_REQUIRED"]

    r = post(client)
    assert r.status_code == 201
    assert r.json()["message"] == CY["text"]["confirmation"]


def test_staff_email_stays_in_english(client, email):
    r = post(client)
    assert r.status_code == 201
    assert load("cy")["email"] == load("en")["email"]
    assert len(email.sent) == 1 and "[CY]" not in email.sent[0].get_content()


def test_unknown_language_on_report_falls_back_to_english(client, email):
    r = post(client, lang="xx")
    assert r.status_code == 201 and r.json()["message"] == EN["text"]["confirmation"]


def test_lines_to_check_are_listed_and_real():
    names = welsh_text.to_check(CY)
    assert names, "drafted lines should be listed for a Welsh speaker to check"
    values = dict(welsh_text._strings({s: CY[s] for s in welsh_text.PUBLIC_SECTIONS}))
    assert all(n in values and not values[n].startswith(welsh_text.PLACEHOLDER) for n in names)


def test_rebuilding_keeps_translations_and_the_check_list():
    cy = json.loads(json.dumps(CY))
    cy["text"]["send"] = "Anfon"
    rebuilt = welsh_text.build(EN, cy)
    assert rebuilt["text"]["send"] == "Anfon"
    assert rebuilt["_to_check"] == CY["_to_check"]
