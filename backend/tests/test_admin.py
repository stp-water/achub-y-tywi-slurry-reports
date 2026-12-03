"""Admin endpoints: login, reports, exports, summary, closed periods, accounts."""
import csv
import io
from datetime import datetime, timedelta, timezone

from tests.conftest import LAT, LNG, PASSWORD, jpeg_bytes, login, make_admin, post_report, report_json


def at(y, m, d):
    return datetime(y, m, d, 12, tzinfo=timezone.utc).isoformat()


def err(r):
    return r.json()["error"]["code"]


# ---------- login / sessions ----------

def test_login_wrong_password(client):
    make_admin(client)
    r = client.post("/api/admin/login", json={"username": "admin", "password": "wrong password!"})
    assert r.status_code == 401 and err(r) == "LOGIN_FAILED"


def test_login_unknown_user(client):
    r = client.post("/api/admin/login", json={"username": "nobody", "password": "x"})
    assert r.status_code == 401 and err(r) == "LOGIN_FAILED"


def test_login_sets_secure_cookie_flags(client):
    make_admin(client)
    r = login(client)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/api" in cookie
    assert r.json()["username"] == "admin"


def test_login_rate_limit(client):
    make_admin(client)
    for _ in range(5):
        client.post("/api/admin/login", json={"username": "admin", "password": "wrong"})
    r = client.post("/api/admin/login", json={"username": "admin", "password": PASSWORD})
    assert r.status_code == 429 and err(r) == "RATE_LIMITED"


def test_disabled_admin_cannot_log_in(client):
    make_admin(client, "old", active=False)
    r = client.post("/api/admin/login", json={"username": "old", "password": PASSWORD})
    assert r.status_code == 403 and err(r) == "ACCOUNT_DISABLED"


def test_admin_endpoints_need_login(client):
    for path in ("/api/admin/me", "/api/admin/reports", "/api/admin/reports/x", "/api/admin/export.csv",
                 "/api/admin/export.geojson", "/api/admin/summary", "/api/admin/summary.csv",
                 "/api/admin/closed-periods", "/api/admin/users", "/api/admin/photos/x"):
        r = client.get(path)
        assert r.status_code == 401 and err(r) == "NOT_LOGGED_IN", path


def test_changes_need_csrf_token(admin_client):
    rid = post_report(admin_client).json()["id"]
    del admin_client.headers["X-CSRF-Token"]
    r = admin_client.patch(f"/api/admin/reports/{rid}", json={"status": "reviewed"})
    assert r.status_code == 403 and err(r) == "CSRF_FAILED"
    admin_client.headers["X-CSRF-Token"] = "wrong"
    assert admin_client.patch(f"/api/admin/reports/{rid}", json={"status": "reviewed"}).status_code == 403


def test_me_and_logout(admin_client):
    assert admin_client.get("/api/admin/me").json()["username"] == "admin"
    assert admin_client.post("/api/admin/logout").status_code == 204
    assert admin_client.get("/api/admin/me").status_code == 401


# ---------- reports ----------

def test_list_newest_first_and_filters(admin_client):
    a = post_report(admin_client, report_json(signs=["A1"], observed_at=at(2026, 11, 2))).json()["id"]
    b = post_report(admin_client, report_json(signs=["B6", "A1"], observed_at=at(2026, 11, 20))).json()["id"]
    c = post_report(admin_client, report_json(observed_at=at(2026, 6, 1))).json()["id"]
    items = admin_client.get("/api/admin/reports").json()
    assert items["total"] == 3 and [i["id"] for i in items["items"]] == [c, b, a]  # newest received first
    by_date = admin_client.get("/api/admin/reports?from=2026-11-01&to=2026-11-30").json()
    assert {i["id"] for i in by_date["items"]} == {a, b}
    by_sign = admin_client.get("/api/admin/reports?sign=B6").json()
    assert [i["id"] for i in by_sign["items"]] == [b]
    both = admin_client.get("/api/admin/reports?sign=A1&sign=B6").json()
    assert [i["id"] for i in both["items"]] == [b]
    page = admin_client.get("/api/admin/reports?page=2&page_size=2").json()
    assert len(page["items"]) == 1 and page["total"] == 3


def test_list_filter_validation(admin_client):
    assert admin_client.get("/api/admin/reports?sign=Z9").status_code == 400
    assert admin_client.get("/api/admin/reports?status=odd").status_code == 400
    assert admin_client.get("/api/admin/reports?from=notadate").status_code == 400
    assert admin_client.get("/api/admin/reports?page_size=500").status_code == 400


def test_report_detail_and_status(admin_client):
    rid = post_report(admin_client, report_json(signs=["A2"], comments="foam"),
                      photos=[("a.jpg", jpeg_bytes((100, 100)), "image/jpeg")]).json()["id"]
    d = admin_client.get(f"/api/admin/reports/{rid}").json()
    assert d["signs"] == [{"code": "A2", "label": "Foam on the water"}]
    assert d["location"]["source"] == "gps" and d["comments"] == "foam"
    assert d["place"]["catchment"]["operational_catchment"] == "Test catchment"
    assert d["place"]["watercourse"]["name"] == "Afon Test" and d["place"]["grid_ref"].startswith("SN ")
    assert "closed_period" in d["flags"] and d["status"] == "new"
    photo = admin_client.get(d["photos"][0]["url"])
    assert photo.status_code == 200 and photo.headers["content-type"] == "image/jpeg"
    assert "no-store" in photo.headers["cache-control"]
    r = admin_client.patch(f"/api/admin/reports/{rid}", json={"status": "reviewed"})
    assert r.json()["status"] == "reviewed" and r.json()["status_changed_by"] == "admin"
    assert admin_client.patch(f"/api/admin/reports/{rid}", json={"status": "deleted"}).status_code == 400


def test_report_not_found(admin_client):
    assert err(admin_client.get("/api/admin/reports/nope")) == "NOT_FOUND"
    assert admin_client.patch("/api/admin/reports/nope", json={"status": "reviewed"}).status_code == 404
    assert admin_client.get("/api/admin/photos/nope").status_code == 404


# ---------- exports ----------

def test_csv_export(admin_client):
    post_report(admin_client, report_json(signs=["A1", "B3"], comments="=HYPERLINK(\"http://x\")", still_happening="no"))
    r = admin_client.get("/api/admin/export.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    lines = [l for l in r.text.splitlines() if l and not l.startswith("#")]
    rows = list(csv.DictReader(io.StringIO("\n".join(lines))))
    row = rows[0]
    assert float(row["latitude"]) == LAT and float(row["longitude"]) == LNG
    assert row["A1"] == "1" and row["B3"] == "1" and row["A2"] == "0" and row["signs"] == "A1;B3"
    assert row["comments"].startswith("'=")  # formula injection blocked
    assert row["operational_catchment"] == "Test catchment" and row["watercourse_name"] == "Afon Test"
    assert row["grid_ref"].startswith("SN ") and row["status"] == "new"
    assert "Natural Resources Wales" in r.text and "Crown copyright" in r.text


def test_geojson_export(admin_client):
    post_report(admin_client, report_json(signs=["A5"]))
    gj = admin_client.get("/api/admin/export.geojson").json()
    assert gj["type"] == "FeatureCollection"
    f = gj["features"][0]
    assert f["geometry"] == {"type": "Point", "coordinates": [LNG, LAT]}  # longitude first (RFC 7946)
    assert f["properties"]["A5"] == 1 and f["properties"]["water_body_id"] == "GB000TEST"


def test_export_filters(admin_client):
    post_report(admin_client, report_json(signs=["A1"]))
    post_report(admin_client, report_json(signs=["B1"]))
    gj = admin_client.get("/api/admin/export.geojson?sign=B1").json()
    assert len(gj["features"]) == 1 and gj["features"][0]["properties"]["B1"] == 1


# ---------- summary ----------

def test_summary(admin_client):
    ids = [post_report(admin_client, report_json(signs=s, still_happening=h, observed_at=at(2025, mo, 10))).json()["id"]
           for s, h, mo in ((["A1", "A3"], "yes", 11), (["A3"], "no", 11), (["B6"], None, 12), (["A1"], "yes", 12))]
    admin_client.patch(f"/api/admin/reports/{ids[3]}", json={"status": "ignored"})
    s = admin_client.get("/api/admin/summary?from=2025-11-01&to=2025-12-31").json()
    assert s["total_reports"] == 3 and s["total_events"] == 3  # ignored left out; no merging -> events = reports
    assert s["by_month"] == [{"month": "2025-11", "reports": 2, "events": 2}, {"month": "2025-12", "reports": 1, "events": 1}]
    assert {x["code"]: x["reports"] for x in s["by_sign"]} == {"A1": 1, "A3": 2, "B6": 1}
    assert s["by_catchment"] == [{"operational_catchment": "Test catchment", "reports": 3}]
    assert s["by_still_happening"] == {"yes": 1, "no": 1, "not_sure": 0, "not_answered": 1}
    assert s["closed_period_may_apply"] == 3  # 10 Nov and 10 Dec are both inside closed periods
    with_ignored = admin_client.get("/api/admin/summary?status=ignored").json()
    assert with_ignored["total_reports"] == 1
    c = admin_client.get("/api/admin/summary.csv?from=2025-11-01&to=2025-12-31")
    assert c.status_code == 200 and "month,2025-11,2,2" in c.text and "slurry-summary" in c.headers["content-disposition"]


def test_summary_counts_merged_events_once(make_client):
    c = make_client(merge_enabled=True)
    make_admin(c)
    login(c)
    post_report(c)
    post_report(c)
    s = c.get("/api/admin/summary").json()
    assert s["total_reports"] == 2 and s["total_events"] == 1


# ---------- closed periods ----------

def test_closed_periods_seeded_from_regulation_18(admin_client):
    body = admin_client.get("/api/admin/closed-periods").json()
    assert {(p["land"], p["soil"], p["start_md"], p["end_md"]) for p in body["closed_periods"]} == {
        ("grassland", "sandy_or_shallow", "09-01", "12-31"), ("grassland", "other", "10-15", "01-15"),
        ("tillage", "sandy_or_shallow", "08-01", "12-31"), ("tillage", "other", "10-01", "01-31")}
    assert body["exemptions"][0]["start_date"] == "2026-10-15" and body["exemptions"][0]["end_date"] == "2026-11-15"


def test_closed_periods_edit_changes_new_flags(admin_client):
    new = {"closed_periods": [{"land": "grassland", "soil": "other", "start_md": "06-01", "end_md": "06-30"}],
           "exemptions": [{"year": 2027, "start_date": "2027-06-10", "end_date": "2027-06-12", "note": "test"}]}
    r = admin_client.put("/api/admin/closed-periods", json=new)
    assert r.status_code == 200 and len(r.json()["closed_periods"]) == 1
    rid = post_report(admin_client, report_json(observed_at=at(2026, 6, 15))).json()["id"]
    assert admin_client.get(f"/api/admin/reports/{rid}").json()["flags"]["closed_period"]["may_apply"] is True


def test_closed_periods_validation(admin_client):
    bad_md = {"closed_periods": [{"land": "grassland", "soil": "other", "start_md": "13-01", "end_md": "01-15"}], "exemptions": []}
    assert admin_client.put("/api/admin/closed-periods", json=bad_md).status_code == 400
    bad_day = {"closed_periods": [{"land": "grassland", "soil": "other", "start_md": "02-30", "end_md": "03-01"}], "exemptions": []}
    assert admin_client.put("/api/admin/closed-periods", json=bad_day).status_code == 400
    bad_land = {"closed_periods": [{"land": "forest", "soil": "other", "start_md": "01-01", "end_md": "01-02"}], "exemptions": []}
    assert admin_client.put("/api/admin/closed-periods", json=bad_land).status_code == 400
    backwards = {"closed_periods": [], "exemptions": [{"year": 2026, "start_date": "2026-11-15", "end_date": "2026-10-15"}]}
    r = admin_client.put("/api/admin/closed-periods", json=backwards)
    assert r.status_code == 400 and r.json()["error"]["field"] == "exemptions"
    assert len(admin_client.get("/api/admin/closed-periods").json()["closed_periods"]) == 4  # unchanged


# ---------- admin accounts ----------

def test_add_list_reset_disable_admins(admin_client):
    r = admin_client.post("/api/admin/users", json={"username": "volunteer1", "password": "a long enough pw"})
    assert r.status_code == 201
    uid = r.json()["id"]
    assert {u["username"] for u in admin_client.get("/api/admin/users").json()} == {"admin", "volunteer1"}
    assert admin_client.post("/api/admin/users", json={"username": "volunteer1", "password": "a long enough pw"}).status_code == 400
    assert admin_client.post("/api/admin/users", json={"username": "v2", "password": "short"}).status_code == 400
    assert admin_client.patch(f"/api/admin/users/{uid}", json={"password": "another long pw"}).status_code == 200
    assert admin_client.patch(f"/api/admin/users/{uid}", json={"is_active": False}).json()["is_active"] is False
    r = admin_client.post("/api/admin/login", json={"username": "volunteer1", "password": "another long pw"})
    assert err(r) == "ACCOUNT_DISABLED"


def test_cannot_disable_yourself(admin_client):
    me_id = next(u["id"] for u in admin_client.get("/api/admin/users").json() if u["username"] == "admin")
    assert admin_client.patch(f"/api/admin/users/{me_id}", json={"is_active": False}).status_code == 400


def test_change_own_password(admin_client):
    bad = admin_client.post("/api/admin/me/password", json={"current_password": "wrong", "new_password": "a new long password"})
    assert bad.status_code == 400
    ok = admin_client.post("/api/admin/me/password", json={"current_password": PASSWORD, "new_password": "a new long password"})
    assert ok.status_code == 204
    admin_client.post("/api/admin/logout")
    assert admin_client.post("/api/admin/login", json={"username": "admin", "password": "a new long password"}).status_code == 200


def test_password_reset_logs_user_out_everywhere(client):
    make_admin(client, "a1")
    make_admin(client, "a2")
    login(client, "a2")
    other = client.cookies.get("ayt_session")
    client.cookies.clear()
    login(client, "a1")
    a2_id = next(u["id"] for u in client.get("/api/admin/users").json() if u["username"] == "a2")
    client.patch(f"/api/admin/users/{a2_id}", json={"password": "brand new password"})
    client.cookies.set("ayt_session", other, path="/api")
    assert client.get("/api/admin/me").status_code == 401
