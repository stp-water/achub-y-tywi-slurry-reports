"""Milestone 5: robustness and security checks.

Large and unusual photos, broken or cut-off uploads, the real spam limit,
injection probes, and proof that the default settings never contact NRW or a
real mail server. Nothing in these tests leaves this computer.
"""
import io

from PIL import Image
from sqlalchemy import func, select

from app.main import create_app
from app.models import Report
from app.settings import Settings
from tests.conftest import post_report, report_json


def count_reports(client):
    with client.app.state.SessionLocal() as db:
        return db.scalar(select(func.count(Report.id)))


def code_of(r):
    return r.json()["error"]["code"]


def stored_image(client, settings, report_id, n=0):
    with client.app.state.SessionLocal() as db:
        name = db.get(Report, report_id).photos[n].file_name
    return Image.open(io.BytesIO((settings.photo_dir / name).read_bytes()))


# ---------- photos straight from phones ----------

def test_iphone_heic_photo_is_accepted_and_stored_as_jpeg(client, settings):
    buf = io.BytesIO()
    Image.new("RGB", (2000, 1500), (40, 110, 60)).save(buf, "HEIF")
    r = post_report(client, photos=[("IMG_0001.HEIC", buf.getvalue(), "image/heic")])
    assert r.status_code == 201, r.text
    img = stored_image(client, settings, r.json()["id"])
    assert img.format == "JPEG" and img.size == (1600, 1200)


def test_sideways_phone_photo_is_stored_upright(client, settings):
    # Phones often save a portrait photo as landscape pixels plus an "Orientation: rotate 90" tag.
    exif = Image.Exif()
    exif[0x0112] = 6
    buf = io.BytesIO()
    Image.new("RGB", (1200, 800), "grey").save(buf, "JPEG", exif=exif)
    r = post_report(client, photos=[("portrait.jpg", buf.getvalue(), "image/jpeg")])
    img = stored_image(client, settings, r.json()["id"])
    assert img.size == (800, 1200) and len(img.getexif()) == 0


def test_three_full_size_phone_photos_are_accepted(client):
    # 12-megapixel photos of about 2.6 MB each, sent unshrunk (as happens if the phone
    # cannot shrink them), three at once: the most a reporter can attach.
    w, h = 4032, 3024
    img = Image.blend(Image.radial_gradient("L").resize((w, h)).convert("RGB"),
                      Image.effect_noise((w, h), 12).convert("RGB"), 0.3)
    big = io.BytesIO()
    img.save(big, "JPEG", quality=92)
    assert len(big.getvalue()) > 2_000_000
    r = post_report(client, photos=[(f"{i}.jpg", big.getvalue(), "image/jpeg") for i in range(3)])
    assert r.status_code == 201


def test_single_photo_over_8_mb_gets_a_clear_message(client):
    big = io.BytesIO()
    Image.effect_noise((4032, 3024), 60).convert("RGB").save(big, "JPEG", quality=92)  # about 9.5 MB
    r = post_report(client, photos=[("huge.jpg", big.getvalue(), "image/jpeg")])
    assert r.status_code == 413 and code_of(r) == "PHOTO_TOO_LARGE" and "smaller photo" in r.json()["error"]["message"]


def test_pixel_bomb_image_is_refused(client):
    # A tiny file that would expand to 81 million pixels in memory.
    buf = io.BytesIO()
    Image.new("1", (9000, 9000)).save(buf, "PNG")
    assert len(buf.getvalue()) < 100_000
    r = post_report(client, photos=[("bomb.png", buf.getvalue(), "image/png")])
    assert r.status_code == 413 and code_of(r) == "PHOTO_TOO_LARGE"
    assert count_reports(client) == 0


def test_cut_off_photo_is_rejected_and_nothing_saved(client):
    buf = io.BytesIO()
    Image.effect_noise((800, 600), 50).convert("RGB").save(buf, "JPEG")
    half = buf.getvalue()[: len(buf.getvalue()) // 2]
    r = post_report(client, photos=[("half.jpg", half, "image/jpeg")])
    assert r.status_code == 400 and code_of(r) == "PHOTO_TYPE_NOT_ALLOWED"
    assert count_reports(client) == 0


# ---------- broken or unusual uploads ----------

def test_broken_upload_body_is_rejected_cleanly(client):
    body = b"--XYZ\r\nContent-Disposition: form-data; name=\"report\"\r\n\r\n{\"client_sub"  # cut off mid-way
    r = client.post("/api/reports", content=body, headers={"Content-Type": "multipart/form-data; boundary=XYZ"})
    assert r.status_code == 400 and "error" in r.json()
    assert count_reports(client) == 0


def test_upload_without_stated_size_is_refused(client):
    # A "chunked" upload does not say its size, so it could skip the size limit.
    def chunks():
        yield b"--XYZ\r\n"
        yield b"x" * 1000
    r = client.post("/api/reports", content=chunks(), headers={"Content-Type": "multipart/form-data; boundary=XYZ"})
    assert r.status_code == 411 and code_of(r) == "LENGTH_REQUIRED"


def test_retry_after_failed_send_does_not_duplicate(client):
    data = report_json()
    first = post_report(client, data)
    retry = post_report(client, data)  # phone lost the reply and tries again
    assert first.status_code == 201 and retry.status_code == 200
    assert retry.json()["reference"] == first.json()["reference"] and count_reports(client) == 1


# ---------- spam limit with the real default setting ----------

def test_default_spam_limit_is_five_reports_per_ten_minutes(make_client):
    assert Settings().report_rate_limit == "5/600"
    c = make_client(report_rate_limit="5/600")
    assert [post_report(c).status_code for _ in range(5)] == [201] * 5
    r = post_report(c)
    assert r.status_code == 429 and code_of(r) == "RATE_LIMITED"
    assert count_reports(c) == 5


# ---------- injection and tampering probes ----------

def test_html_and_script_in_comments_are_kept_as_plain_text(admin_client):
    evil = '<script>alert(1)</script><img src=x onerror=alert(2)>'
    rid = post_report(admin_client, comments=evil).json()["id"]
    r = admin_client.get(f"/api/admin/reports/{rid}")
    assert r.headers["content-type"].startswith("application/json")
    assert r.json()["comments"] == evil  # stored unchanged; the admin page shows it as text (see e2e test)


def test_sql_injection_probes_in_admin_filters_are_rejected(admin_client):
    post_report(admin_client)
    for params in ({"sign": "' OR 1=1--"}, {"status": "new' OR '1'='1"}, {"from": "2026-01-01'; DROP TABLE reports;--"},
                   {"page_size": "1; DELETE FROM reports"}):
        r = admin_client.get("/api/admin/reports", params=params)
        assert r.status_code in (400, 422) and "error" in r.json(), params
    assert admin_client.get("/api/admin/reports").json()["total"] == 1


def test_photo_address_cannot_reach_other_files(admin_client):
    for bad in ("..%2F..%2Fapp%2Fsettings.py", "%2Fetc%2Fpasswd", "1%20OR%201=1"):
        assert admin_client.get(f"/api/admin/photos/{bad}").status_code == 404


def test_admin_data_is_not_readable_from_another_website(admin_client):
    r = admin_client.get("/api/admin/reports", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in r.headers


# ---------- nothing leaves this computer by default ----------

def test_default_settings_never_contact_nrw_or_real_inboxes(tmp_path, monkeypatch):
    for var in ("NRW_API_KEY", "REPORT_EMAIL_TO", "SMTP_HOST", "APP_ENV"):
        monkeypatch.delenv(var, raising=False)
    s = Settings()
    s.database_url = f"sqlite:///{tmp_path / 'x.db'}"
    s.reference_data_dir = tmp_path
    app = create_app(s)
    assert app.state.nrw_client is None                       # no NRW calls without a key
    assert not s.weather_enabled and not s.river_level_enabled
    assert s.report_email_to.endswith("@example.org")         # reserved test domain (RFC 2606)
    assert s.app_env != "production"                          # real mail servers are refused outside production


def test_replies_are_compressed_for_weak_signal(client):
    r = client.get("/api/config/public", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers.get("content-encoding") == "gzip"
