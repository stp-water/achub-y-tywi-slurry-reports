"""Public endpoints and every validation rule for sending a report."""
import io
import json

from PIL import Image
from sqlalchemy import func, select

from app.models import Photo, Report
from tests.conftest import LAT, LNG, ORIGIN, hours_ago, jpeg_bytes, post_report, report_json


def get_report(client, report_id):
    with client.app.state.SessionLocal() as db:
        return db.get(Report, report_id)


def count_reports(client):
    with client.app.state.SessionLocal() as db:
        return db.scalar(select(func.count(Report.id)))


# ---------- GET /api/config/public ----------

def test_public_config(client):
    r = client.get("/api/config/public")
    assert r.status_code == 200
    body = r.json()
    assert [s["code"] for s in body["signs"]["A"]] == ["A1", "A2", "A3", "A4", "A5"]
    assert [s["code"] for s in body["signs"]["B"]] == [f"B{i}" for i in range(1, 8)]
    assert body["nrw"]["hotline"] == "0300 065 3000"
    assert body["nrw"]["url"].startswith("https://naturalresources.wales/")
    assert body["privacy_url"] is None
    assert body["limits"]["max_photos"] == 3
    assert "If you are unsure, still always report it!" in body["text"]["not_slurry_help"]


def test_unknown_language_falls_back_to_english(client):
    assert client.get("/api/config/public?lang=xx").json()["lang"] == "en"


# ---------- POST /api/reports: success ----------

def test_minimal_report_is_saved_enriched_and_emailed(client, email):
    r = post_report(client)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["reference"].startswith("AYT-") and len(body["reference"]) == 9
    rep = get_report(client, body["id"])
    assert rep.location_source == "gps" and rep.accuracy_m == 12
    assert rep.event_time == rep.received_at
    # place context from the local reference files
    assert rep.place_status == "ok"
    assert rep.grid_ref.startswith("SN ")
    assert rep.operational_catchment == "Test catchment"
    assert rep.water_body_id == "GB000TEST"
    assert rep.watercourse_name == "Afon Test" and rep.watercourse_distance_m < 500
    # weather off by default -> not available, never blocks the report
    assert rep.weather_status == "not_available" and rep.river_level_status == "not_available"
    # one email, with the essentials
    assert rep.email_status == "sent" and len(email.sent) == 1
    text = email.sent[0].get_content()
    assert body["reference"] in email.sent[0]["Subject"]
    assert "openstreetmap.org/?mlat=" in text and "Afon Test" in text and f"#report/{rep.id}" in text


def test_full_report_fields_are_stored(client, email):
    data = report_json(signs=["A1", "A3", "B6"], still_happening="yes", comments="  Brown foam below bridge  ",
                       site_location={"lat": LAT + 0.002, "lng": LNG + 0.003},
                       observed_at=hours_ago(3), device_time=hours_ago(0))
    r = post_report(client, data)
    assert r.status_code == 201
    rep = get_report(client, r.json()["id"])
    assert rep.sign_codes == ["A1", "A3", "B6"]
    assert rep.still_happening == "yes"
    assert rep.comments == "Brown foam below bridge"
    assert rep.site_lat == LAT + 0.002
    assert rep.event_time == rep.observed_at and rep.observed_at < rep.received_at
    assert rep.device_time is not None
    assert "A3 Slurry smell" in email.sent[0].get_content()


def test_pin_location_is_accepted(client):
    data = report_json(location={"lat": LAT, "lng": LNG, "source": "pin"})
    assert post_report(client, data).status_code == 201


def test_same_submission_twice_creates_one_report(client, email):
    data = report_json()
    first = post_report(client, data)
    second = post_report(client, data)
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert count_reports(client) == 1 and len(email.sent) == 1


def test_email_failure_never_loses_the_report(client, email):
    email.fail = True
    r = post_report(client)
    assert r.status_code == 201
    assert get_report(client, r.json()["id"]).email_status == "failed"


def test_place_lookup_failure_never_loses_the_report(client):
    class Broken:
        has_data = True
        def lookup(self, lat, lng):
            raise RuntimeError("boom")
    client.app.state.place_lookup = Broken()
    r = post_report(client)
    assert r.status_code == 201
    assert get_report(client, r.json()["id"]).place_status == "not_available"


def test_report_outside_reference_area_still_saved(client):
    r = post_report(client, report_json(location={"lat": 51.48, "lng": -3.18, "source": "gps"}))
    rep = get_report(client, r.json()["id"])
    assert rep.operational_catchment is None and rep.watercourse_name is None and rep.grid_ref.startswith("ST ")


# ---------- POST /api/reports: validation ----------

def error_of(r):
    return r.json()["error"]


def test_missing_location_is_rejected(client):
    data = report_json()
    del data["location"]
    r = post_report(client, data)
    assert r.status_code == 400 and error_of(r)["code"] == "LOCATION_REQUIRED" and error_of(r)["field"] == "location"
    assert count_reports(client) == 0


def test_incomplete_location_is_rejected(client):
    r = post_report(client, report_json(location={"lat": LAT, "source": "gps"}))
    assert error_of(r)["code"] == "LOCATION_REQUIRED"


def test_location_out_of_range_is_rejected(client):
    r = post_report(client, report_json(location={"lat": 95, "lng": LNG, "source": "gps"}))
    assert error_of(r)["code"] == "LOCATION_REQUIRED"


def test_bad_location_source_is_rejected(client):
    r = post_report(client, report_json(location={"lat": LAT, "lng": LNG, "source": "guess"}))
    assert r.status_code == 400


def test_not_json_is_rejected(client):
    r = post_report(client, "this is not json")
    assert r.status_code == 400 and error_of(r) == {"code": "VALIDATION_ERROR", "field": "report",
                                                   "message": error_of(r)["message"]}


def test_json_list_is_rejected(client):
    assert error_of(post_report(client, "[1,2]"))["code"] == "VALIDATION_ERROR"


def test_report_part_missing_is_rejected(client):
    r = client.post("/api/reports", data={})
    assert r.status_code == 400 and error_of(r)["code"] == "VALIDATION_ERROR"


def test_unknown_field_is_rejected(client):
    """No extra fields: e.g. a reporter name/email must not be stored."""
    r = post_report(client, report_json(email="someone@example.org"))
    assert r.status_code == 400 and error_of(r)["field"] == "email"


def test_bad_submission_id_is_rejected(client):
    assert post_report(client, report_json(client_submission_id="abc")).status_code == 400


def test_unknown_sign_code_is_rejected(client):
    r = post_report(client, report_json(signs=["A1", "Z9"]))
    assert r.status_code == 400 and error_of(r)["field"] == "signs"


def test_repeated_sign_code_is_rejected(client):
    assert post_report(client, report_json(signs=["A1", "A1"])).status_code == 400


def test_bad_still_happening_is_rejected(client):
    assert post_report(client, report_json(still_happening="maybe")).status_code == 400


def test_comments_too_long_is_rejected(client):
    r = post_report(client, report_json(comments="x" * 2001))
    assert r.status_code == 400 and error_of(r)["field"] == "comments"


def test_comments_control_characters_removed(client):
    r = post_report(client, report_json(comments="foam\x00\x07 <b>here</b>"))
    assert get_report(client, r.json()["id"]).comments == "foam <b>here</b>"  # stored as plain text


def test_observed_time_in_future_is_rejected(client):
    r = post_report(client, report_json(observed_at=hours_ago(-1)))
    assert r.status_code == 400 and error_of(r)["field"] == "observed_at"


def test_error_message_is_readable(client):
    data = report_json()
    del data["location"]
    assert "location" in error_of(post_report(client, data))["message"].lower()


# ---------- photos ----------

def test_photo_is_resized_and_all_metadata_removed(client, settings):
    original = jpeg_bytes()
    assert b"TestCam" in original  # the test photo really has metadata
    r = post_report(client, photos=[("river.jpg", original, "image/jpeg")])
    assert r.status_code == 201
    rep = get_report(client, r.json()["id"])
    assert len(rep.photos) == 1
    stored = (settings.photo_dir / rep.photos[0].file_name).read_bytes()
    img = Image.open(io.BytesIO(stored))
    assert max(img.size) == 1600 and img.format == "JPEG"
    assert len(img.getexif()) == 0 and b"TestCam" not in stored and b"Exif" not in stored


def test_png_photo_is_accepted(client):
    buf = io.BytesIO()
    Image.new("RGB", (100, 80), "blue").save(buf, "PNG")
    assert post_report(client, photos=[("a.png", buf.getvalue(), "image/png")]).status_code == 201


def test_non_image_with_jpg_name_is_rejected(client, settings):
    r = post_report(client, photos=[("photo.jpg", b"<?php echo 'hi'; ?>", "image/jpeg")])
    assert r.status_code == 400 and error_of(r)["code"] == "PHOTO_TYPE_NOT_ALLOWED"
    assert count_reports(client) == 0


def test_gif_is_rejected(client):
    buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buf, "GIF")
    r = post_report(client, photos=[("a.gif", buf.getvalue(), "image/gif")])
    assert error_of(r)["code"] == "PHOTO_TYPE_NOT_ALLOWED"


def test_too_many_photos_is_rejected(client):
    small = jpeg_bytes((50, 50))
    r = post_report(client, photos=[(f"{i}.jpg", small, "image/jpeg") for i in range(4)])
    assert r.status_code == 400 and error_of(r)["code"] == "TOO_MANY_PHOTOS"


def test_photo_too_large_is_rejected(make_client):
    c = make_client(max_photo_mb=0.01)
    r = post_report(c, photos=[("big.jpg", jpeg_bytes((800, 800)) + b"\0" * 20000, "image/jpeg")])
    assert r.status_code == 413 and error_of(r)["code"] == "PHOTO_TOO_LARGE"


def test_whole_request_too_large_is_rejected(make_client):
    c = make_client(max_request_mb=0.01)
    r = post_report(c, photos=[("big.jpg", b"\xff" * 50000, "image/jpeg")])
    assert r.status_code == 413 and error_of(r)["code"] == "REQUEST_TOO_LARGE"


# ---------- spam protection, CORS, headers ----------

def test_rate_limit(make_client):
    c = make_client(report_rate_limit="2/600")
    assert post_report(c).status_code == 201
    assert post_report(c).status_code == 201
    r = post_report(c)
    assert r.status_code == 429 and error_of(r)["code"] == "RATE_LIMITED" and int(r.headers["Retry-After"]) > 0


def test_cors_allows_only_the_frontend(client):
    ok = client.options("/api/reports", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == ORIGIN
    bad = client.options("/api/reports", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


def test_security_headers_and_unknown_path(client):
    r = client.get("/api/nothing-here")
    assert r.status_code == 404 and error_of(r)["code"] == "NOT_FOUND"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_health(client):
    assert client.get("/api/health").json() == {"ok": True}
