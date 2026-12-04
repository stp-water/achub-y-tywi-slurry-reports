"""Closed-period flag, NRW rainfall/river level, merging, retention, email safety, grid refs."""
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app.models import Report
from app.services import flags, retention
from app.services.email import EmailSafetyError, SmtpSender
from app.services.geo import grid_ref
from app.services.nrw import NrwClient
from app.timeutil import iso, utcnow
from tests.conftest import LAT, LNG, post_report, report_json


def get_report(client, report_id):
    with client.app.state.SessionLocal() as db:
        return db.get(Report, report_id)


def at(y, m, d, h=12):
    return datetime(y, m, d, h, tzinfo=timezone.utc).isoformat()


# ---------- closed-period flag ----------

class P:  # simple stand-in for a ClosedPeriod row
    def __init__(self, land, soil, s, e):
        self.land, self.soil, self.start_md, self.end_md = land, soil, s, e


def test_period_crossing_new_year():
    assert flags.in_period(date(2026, 1, 10), "10-15", "01-15")
    assert flags.in_period(date(2026, 10, 15), "10-15", "01-15")
    assert not flags.in_period(date(2026, 1, 16), "10-15", "01-15")
    assert flags.in_period(date(2026, 9, 1), "09-01", "12-31")
    assert not flags.in_period(date(2026, 8, 31), "09-01", "12-31")


def test_flag_in_december_matches_all_four_periods(client):
    r = post_report(client, report_json(observed_at=at(2025, 12, 3)))
    cp = get_report(client, r.json()["id"]).flags_json["closed_period"]
    assert cp["may_apply"] is True and len(cp["matches"]) == 4
    assert "may be in a closed period" in cp["text"].lower() and "illegal" not in cp["text"].lower()
    assert cp["exemption"] is None


def test_flag_in_june_is_false(client):
    r = post_report(client, report_json(observed_at=at(2026, 6, 1)))
    cp = get_report(client, r.json()["id"]).flags_json["closed_period"]
    assert cp["may_apply"] is False and cp["matches"] == []


def test_flag_in_august_only_tillage_sandy(client):
    r = post_report(client, report_json(observed_at=at(2026, 8, 10)))
    cp = get_report(client, r.json()["id"]).flags_json["closed_period"]
    assert [(m["land"], m["soil"]) for m in cp["matches"]] == [("tillage", "sandy_or_shallow")]


def test_flag_mentions_2026_exemption(client):
    r = post_report(client, report_json(observed_at=at(2026, 10, 20)))
    cp = get_report(client, r.json()["id"]).flags_json["closed_period"]
    assert cp["may_apply"] and cp["exemption"]["year"] == 2026
    assert "poultry" in cp["text"]


def test_flag_uses_uk_date_not_utc(client):
    # 23:30 UTC on 31 Aug 2026 is 00:30 on 1 Sep in the UK (BST) -> grassland sandy period starts
    r = post_report(client, report_json(observed_at="2026-08-31T23:30:00+00:00"))
    cp = get_report(client, r.json()["id"]).flags_json["closed_period"]
    assert ("grassland", "sandy_or_shallow") in [(m["land"], m["soil"]) for m in cp["matches"]]


# ---------- NRW rainfall and river level (simulated NRW API) ----------

def fake_nrw(event_time: datetime, fail=False):
    """Simulates the documented NRW responses: byLocation returns stations with
    parameters; historical returns readings."""
    rain_times = [event_time - timedelta(hours=h) for h in (30, 20, 10, 1)]
    level_times = [event_time - timedelta(minutes=m) for m in (120, 60, 15)]

    def handler(request: httpx.Request):
        assert request.headers["Ocp-Apim-Subscription-Key"] == "test-key"
        if fail:
            return httpx.Response(500)
        if request.url.path.endswith("/byLocation"):
            return httpx.Response(200, json={"type": "FeatureCollection", "features": [
                {"geometry": {"coordinates": [LNG + 0.05, LAT]},
                 "properties": {"Location": 1001, "NameEN": "Test rain gauge", "TitleEN": "Rainfall",
                                "parameters": [{"Parameter": 10, "paramNameEN": "Rainfall", "units": "mm"}]}},
                {"geometry": {"coordinates": [LNG + 0.03, LAT]},
                 "properties": {"Location": 2002, "NameEN": "Test river station", "TitleEN": "River Level",
                                "parameters": [{"Parameter": 20, "paramNameEN": "Level", "units": "m"}]}},
            ]})
        loc = request.url.params["location"]
        if loc == "1001":
            readings = [{"time": iso(t), "Value": v} for t, v in zip(rain_times, (5.0, 1.2, 2.0, 0.4))]
        else:
            readings = [{"time": iso(t), "Value": v} for t, v in zip(level_times, (1.10, 1.20, 1.42))]
        return httpx.Response(200, json={"properties": {"parameterReadings": readings}})

    return NrwClient("https://api.example/rivers-and-seas/v1", "test-key", transport=httpx.MockTransport(handler))


def test_rainfall_and_river_level_are_added(make_client, email):
    event = utcnow() - timedelta(hours=2)
    c = make_client(nrw_client=fake_nrw(event), weather_enabled=True, river_level_enabled=True)
    r = post_report(c, report_json(observed_at=event.replace(tzinfo=timezone.utc).isoformat()))
    rep = get_report(c, r.json()["id"])
    assert rep.weather_status == "ok"
    assert rep.weather_json["rainfall_mm"] == 3.6  # 1.2 + 2.0 + 0.4 within 24 h; the 30 h reading is excluded
    assert rep.weather_json["gauge_name"] == "Test rain gauge" and rep.weather_json["source"] == "Natural Resources Wales"
    assert 3 < rep.weather_json["distance_km"] < 4
    assert rep.river_level_status == "ok"
    assert rep.river_level_json["level_m"] == 1.42 and rep.river_level_json["trend"] == "rising"
    text = email.sent[0].get_content()
    assert "3.6 mm" in text and "1.42 m, rising" in text


def test_nrw_failure_never_loses_the_report(make_client, email):
    c = make_client(nrw_client=fake_nrw(utcnow(), fail=True), weather_enabled=True, river_level_enabled=True)
    r = post_report(c)
    assert r.status_code == 201
    rep = get_report(c, r.json()["id"])
    assert rep.weather_status == "not_available" and rep.river_level_status == "not_available"
    assert rep.email_status == "sent" and "Rainfall: not available" in email.sent[0].get_content()


def test_weather_enabled_without_key_is_not_available(make_client):
    c = make_client(nrw_client=None, weather_enabled=True)
    rep = get_report(c, post_report(c).json()["id"])
    assert rep.weather_status == "not_available"


# ---------- merging repeated reports ----------

def test_merge_off_by_default(client):
    a, b = post_report(client).json(), post_report(client).json()
    assert get_report(client, a["id"]).merge_group_id is None and get_report(client, b["id"]).merge_group_id is None


def test_merge_links_nearby_reports_and_keeps_all(make_client):
    c = make_client(merge_enabled=True, merge_distance_m=1000, merge_window_hours=24)
    a = post_report(c).json()["id"]
    b = post_report(c, report_json(location={"lat": LAT + 0.003, "lng": LNG, "source": "gps"})).json()["id"]  # ~330 m
    far = post_report(c, report_json(location={"lat": LAT + 0.1, "lng": LNG, "source": "gps"})).json()["id"]   # ~11 km
    late = post_report(c, report_json(observed_at=(utcnow() - timedelta(hours=48)).replace(tzinfo=timezone.utc).isoformat())).json()["id"]
    ra, rb = get_report(c, a), get_report(c, b)
    assert ra.merge_group_id and ra.merge_group_id == rb.merge_group_id
    assert get_report(c, far).merge_group_id is None and get_report(c, late).merge_group_id is None


# ---------- retention ----------

def _age(client, report_id, days):
    with client.app.state.SessionLocal() as db:
        r = db.get(Report, report_id)
        r.received_at = utcnow() - timedelta(days=days)
        r.weather_json, r.weather_status = {"rainfall_mm": 1}, "ok"
        db.commit()


def test_retention_off_does_nothing(client, settings):
    rid = post_report(client, report_json(comments="hello")).json()["id"]
    _age(client, rid, 5000)
    with client.app.state.SessionLocal() as db:
        assert retention.run(db, settings) == {"enabled": False}
    assert get_report(client, rid).comments == "hello"


def test_retention_clears_old_personal_data_and_weather(client, settings):
    from tests.conftest import jpeg_bytes
    old = post_report(client, report_json(comments="old", signs=["A1"]), photos=[("a.jpg", jpeg_bytes((50, 50)), "image/jpeg")]).json()["id"]
    mid = post_report(client, report_json(comments="mid")).json()["id"]
    new = post_report(client, report_json(comments="new")).json()["id"]
    _age(client, old, 800)
    _age(client, mid, 400)
    photo_file = settings.photo_dir / get_report(client, old).photos[0].file_name
    settings.retention_enabled = True
    with client.app.state.SessionLocal() as db:
        assert retention.run(db, settings) == {"enabled": True, "personal_cleared": 1, "weather_cleared": 2}
    o, m, n = get_report(client, old), get_report(client, mid), get_report(client, new)
    assert o.comments is None and o.photos == [] and not photo_file.exists() and o.personal_data_cleared_at
    assert o.sign_codes == ["A1"] and o.lat == LAT  # statistics kept
    assert o.weather_status == "expired" and m.weather_status == "expired" and m.comments == "mid"
    assert n.comments == "new"


# ---------- email safety ----------

def test_email_refuses_real_server_outside_production(settings):
    settings.smtp_host = "smtp.realprovider.example"
    with pytest.raises(EmailSafetyError):
        SmtpSender(settings).send(None)


def test_email_refuses_when_not_configured(settings):
    settings.smtp_host = ""
    with pytest.raises(EmailSafetyError):
        SmtpSender(settings).send(None)


# ---------- grid references ----------

def test_grid_ref_format():
    assert grid_ref(LAT, LNG).startswith("SN ")
    assert len(grid_ref(LAT, LNG).split()) == 3
    assert grid_ref(51.5007, -0.1246).startswith("TQ 30")   # Westminster
    assert grid_ref(56.7969, -5.0036).startswith("NN 16")   # Ben Nevis
