"""Test set-up. Every test gets its own temporary database, photo folder,
fake email sender and tiny reference data. Nothing leaves this computer:
no email is sent and NRW is never called."""
import io
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.models import Admin
from app.services.auth import hash_password
from app.services.place import PlaceLookup
from app.settings import Settings
from app.timeutil import utcnow

ORIGIN = "https://report.example.org"
PASSWORD = "correct horse battery"


class FakeEmail:
    def __init__(self):
        self.sent, self.fail = [], False

    def send(self, msg):
        if self.fail:
            raise ConnectionError("mail server down")
        self.sent.append(msg)


def write_reference(ref_dir):
    """A 10 km square 'Test catchment' near Llandeilo, one water body and one river line (BNG metres)."""
    ref_dir.mkdir(parents=True, exist_ok=True)
    sq = [[[255000, 215000], [270000, 215000], [270000, 230000], [255000, 230000], [255000, 215000]]]
    cat = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": sq},
         "properties": {"layer": "operational_catchment", "id": "C0", "name": "Test catchment"}},
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": sq},
         "properties": {"layer": "water_body", "id": "GB000TEST", "name": "Test water body"}}]}
    riv = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[255000, 222200], [270000, 222200]]},
         "properties": {"name": "Afon Test", "id": "RIVER-1"}}]}
    (ref_dir / "catchments.geojson").write_text(json.dumps(cat))
    (ref_dir / "rivers.geojson").write_text(json.dumps(riv))


@pytest.fixture
def settings(tmp_path, monkeypatch):
    write_reference(tmp_path / "ref")
    s = Settings()
    s.app_env = "development"
    s.database_url = f"sqlite:///{tmp_path / 'test.db'}"
    s.photo_dir = tmp_path / "photos"
    s.reference_data_dir = tmp_path / "ref"
    s.frontend_origin = ORIGIN
    s.cookie_secure = False
    s.report_rate_limit = "100/600"
    s.login_rate_limit = "5/900"
    s.weather_enabled = False
    s.river_level_enabled = False
    s.merge_enabled = False
    s.retention_enabled = False
    s.smtp_host = ""
    return s


@pytest.fixture
def email():
    return FakeEmail()


@pytest.fixture
def make_client(settings, email):
    def _make(nrw_client=None, **overrides):
        for k, v in overrides.items():
            setattr(settings, k, v)
        app = create_app(settings, email_sender=email, nrw_client=nrw_client,
                         place_lookup=PlaceLookup(settings.reference_data_dir))
        return TestClient(app)
    return _make


@pytest.fixture
def client(make_client):
    return make_client()


# Llandeilo area: inside the test catchment, about 20 m from "Afon Test"
LAT, LNG = 51.8836, -3.9926


def report_json(**kw):
    data = {"client_submission_id": str(uuid.uuid4()),
            "location": {"lat": LAT, "lng": LNG, "source": "gps", "accuracy_m": 12}}
    data.update(kw)
    return data


def post_report(client, data=None, photos=None, **kw):
    data = data if data is not None else report_json(**kw)
    body = data if isinstance(data, str) else json.dumps(data)
    files = [("photos", (name, content, ctype)) for name, content, ctype in (photos or [])]
    return client.post("/api/reports", data={"report": body}, files=files or None)


def jpeg_bytes(size=(3000, 2000), gps=True) -> bytes:
    img = Image.new("RGB", size, (120, 90, 60))
    exif = Image.Exif()
    exif[0x010F] = "TestCam"         # Make
    exif[0x0110] = "Model X"         # Model
    if gps:
        exif[0x8825] = {1: "N", 2: (51.0, 53.0, 1.0), 3: "W", 4: (3.0, 59.0, 33.0)}
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def make_admin(client, username="admin", password=PASSWORD, active=True):
    with client.app.state.SessionLocal() as db:
        db.add(Admin(username=username, password_hash=hash_password(password), is_active=active, created_at=utcnow()))
        db.commit()


def login(client, username="admin", password=PASSWORD):
    r = client.post("/api/admin/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    client.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    return r


@pytest.fixture
def admin_client(client):
    make_admin(client)
    login(client)
    return client


def iso_utc(dt: datetime) -> str:
    return dt.replace(tzinfo=timezone.utc).isoformat()


def hours_ago(h: float) -> str:
    return iso_utc(utcnow() - timedelta(hours=h))
