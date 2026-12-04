"""Admin endpoints (login required)."""
from datetime import date, datetime, time, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from sqlalchemy import delete, func, select

from .. import serializers
from ..deps import client_ip, get_db, require_admin
from ..errors import ApiError
from ..i18n import all_sign_codes
from ..models import Admin, ClosedPeriod, Exemption, Photo, Report, ReportSign
from ..schemas import AdminPatchIn, ClosedPeriodsIn, LoginIn, NewAdminIn, OwnPasswordIn, StatusIn
from ..services import auth, export, summary
from ..timeutil import UK, iso, utcnow

router = APIRouter(prefix="/api/admin")
NO_STORE = {"Cache-Control": "no-store"}


# ---------- login ----------

@router.post("/login")
def login(body: LoginIn, request: Request, db=Depends(get_db)):
    s = request.app.state.settings
    key = f"{client_ip(request)}|{body.username.lower()}"
    wait = request.app.state.login_limiter.check(key)
    if wait is not None:
        raise ApiError(429, "RATE_LIMITED", headers={"Retry-After": str(wait)})
    admin = auth.authenticate(db, body.username, body.password)
    if admin is None:
        raise ApiError(401, "LOGIN_FAILED")
    if not admin.is_active:
        raise ApiError(403, "ACCOUNT_DISABLED")
    request.app.state.login_limiter.reset(key)
    token, csrf = auth.create_session(db, admin, s.session_hours)
    resp = JSONResponse({"username": admin.username, "csrf_token": csrf}, headers=NO_STORE)
    resp.set_cookie(auth.COOKIE_NAME, token, max_age=s.session_hours * 3600, httponly=True,
                    secure=s.cookie_secure, samesite="lax", path="/api")
    return resp


@router.post("/logout", status_code=204)
def logout(request: Request, _=Depends(require_admin), db=Depends(get_db)):
    auth.end_session(db, request.cookies.get(auth.COOKIE_NAME))
    resp = Response(status_code=204)
    resp.delete_cookie(auth.COOKIE_NAME, path="/api")
    return resp


@router.get("/me")
def me(ctx=Depends(require_admin)):
    session, admin = ctx
    return JSONResponse({"username": admin.username, "csrf_token": session.csrf_token}, headers=NO_STORE)


@router.post("/me/password", status_code=204)
def change_own_password(body: OwnPasswordIn, request: Request, ctx=Depends(require_admin), db=Depends(get_db)):
    _, admin = ctx
    admin = db.get(Admin, admin.id)
    if not auth.verify_password(admin.password_hash, body.current_password):
        raise ApiError(400, "VALIDATION_ERROR", field="current_password")
    _check_password(request, body.new_password, "new_password")
    admin.password_hash = auth.hash_password(body.new_password)
    db.commit()
    return Response(status_code=204)


# ---------- reports ----------

def _filtered(db, date_from, date_to, sign, status, default_exclude_ignored=False):
    q = select(Report)
    if date_from:
        q = q.where(Report.event_time >= _uk_day_start(date_from))
    if date_to:
        q = q.where(Report.event_time < _uk_day_start(date_to + timedelta(days=1)))
    for code in sign or []:
        if code not in all_sign_codes():
            raise ApiError(400, "VALIDATION_ERROR", field="sign")
        q = q.where(Report.id.in_(select(ReportSign.report_id).where(ReportSign.code == code)))
    if status:
        if status not in ("new", "reviewed", "ignored"):
            raise ApiError(400, "VALIDATION_ERROR", field="status")
        q = q.where(Report.status == status)
    elif default_exclude_ignored:
        q = q.where(Report.status != "ignored")
    return q


def _uk_day_start(d: date) -> datetime:
    from datetime import timezone
    return datetime.combine(d, time.min, tzinfo=UK).astimezone(timezone.utc).replace(tzinfo=None)


@router.get("/reports")
def list_reports(_=Depends(require_admin), db=Depends(get_db), date_from: date | None = Query(None, alias="from"),
                 date_to: date | None = Query(None, alias="to"), sign: list[str] | None = Query(None),
                 status: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100)):
    q = _filtered(db, date_from, date_to, sign, status)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Report.received_at.desc(), Report.id).offset((page - 1) * page_size).limit(page_size)).all()
    return JSONResponse({"items": [serializers.summary(r) for r in rows], "total": total, "page": page,
                         "page_size": page_size}, headers=NO_STORE)


@router.get("/reports/{report_id}")
def get_report(report_id: str, _=Depends(require_admin), db=Depends(get_db)):
    r = db.get(Report, report_id)
    if r is None:
        raise ApiError(404, "NOT_FOUND")
    return JSONResponse(serializers.detail(db, r), headers=NO_STORE)


@router.patch("/reports/{report_id}")
def set_status(report_id: str, body: StatusIn, ctx=Depends(require_admin), db=Depends(get_db)):
    r = db.get(Report, report_id)
    if r is None:
        raise ApiError(404, "NOT_FOUND")
    r.status, r.status_changed_at, r.status_changed_by = body.status, utcnow(), ctx[1].username
    db.commit()
    return JSONResponse(serializers.detail(db, r), headers=NO_STORE)


@router.get("/photos/{photo_id}")
def get_photo(photo_id: str, request: Request, _=Depends(require_admin), db=Depends(get_db)):
    p = db.get(Photo, photo_id)
    path = Path(request.app.state.settings.photo_dir, p.file_name) if p else None
    if p is None or not path.exists():
        raise ApiError(404, "NOT_FOUND")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


def _export_name(ext, name="slurry-reports"):
    return f'attachment; filename="{name}-{date.today().isoformat()}.{ext}"'


@router.get("/export.csv")
def export_csv(_=Depends(require_admin), db=Depends(get_db), date_from: date | None = Query(None, alias="from"),
               date_to: date | None = Query(None, alias="to"), sign: list[str] | None = Query(None), status: str | None = None):
    rows = db.scalars(_filtered(db, date_from, date_to, sign, status).order_by(Report.event_time)).all()
    return PlainTextResponse(export.to_csv(rows), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": _export_name("csv"), **NO_STORE})


@router.get("/export.geojson")
def export_geojson(_=Depends(require_admin), db=Depends(get_db), date_from: date | None = Query(None, alias="from"),
                   date_to: date | None = Query(None, alias="to"), sign: list[str] | None = Query(None), status: str | None = None):
    rows = db.scalars(_filtered(db, date_from, date_to, sign, status).order_by(Report.event_time)).all()
    return JSONResponse(export.to_geojson(rows), media_type="application/geo+json",
                        headers={"Content-Disposition": _export_name("geojson"), **NO_STORE})


# ---------- summary ----------

def _summary(db, date_from, date_to, status):
    rows = db.scalars(_filtered(db, date_from, date_to, None, status, default_exclude_ignored=True)).all()
    return summary.build(rows, date_from, date_to)


@router.get("/summary")
def get_summary(_=Depends(require_admin), db=Depends(get_db), date_from: date | None = Query(None, alias="from"),
                date_to: date | None = Query(None, alias="to"), status: str | None = None):
    return JSONResponse(_summary(db, date_from, date_to, status), headers=NO_STORE)


@router.get("/summary.csv")
def get_summary_csv(_=Depends(require_admin), db=Depends(get_db), date_from: date | None = Query(None, alias="from"),
                    date_to: date | None = Query(None, alias="to"), status: str | None = None):
    return PlainTextResponse(summary.to_csv(_summary(db, date_from, date_to, status)), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": _export_name("csv", "slurry-summary"), **NO_STORE})


# ---------- closed periods ----------

def _periods_json(db):
    return {
        "closed_periods": [{"land": p.land, "soil": p.soil, "start_md": p.start_md, "end_md": p.end_md,
                            "regulation": p.regulation} for p in db.scalars(select(ClosedPeriod).order_by(ClosedPeriod.id))],
        "exemptions": [{"year": e.year, "start_date": e.start_date.isoformat(), "end_date": e.end_date.isoformat(),
                        "note": e.note} for e in db.scalars(select(Exemption).order_by(Exemption.start_date))],
    }


@router.get("/closed-periods")
def get_closed_periods(_=Depends(require_admin), db=Depends(get_db)):
    return _periods_json(db)


@router.put("/closed-periods")
def put_closed_periods(body: ClosedPeriodsIn, _=Depends(require_admin), db=Depends(get_db)):
    for e in body.exemptions:
        if e.end_date < e.start_date:
            raise ApiError(400, "VALIDATION_ERROR", field="exemptions")
    db.execute(delete(ClosedPeriod))
    db.execute(delete(Exemption))
    for p in body.closed_periods:
        db.add(ClosedPeriod(**p.model_dump()))
    for e in body.exemptions:
        db.add(Exemption(**e.model_dump()))
    db.commit()
    return _periods_json(db)


# ---------- admin accounts ----------

def _check_password(request: Request, password: str, field: str):
    if len(password) < request.app.state.settings.min_password_length:
        raise ApiError(400, "VALIDATION_ERROR", field=field)


def _user_json(a: Admin):
    return {"id": a.id, "username": a.username, "is_active": a.is_active, "last_login_at": iso(a.last_login_at)}


@router.get("/users")
def list_users(_=Depends(require_admin), db=Depends(get_db)):
    return [_user_json(a) for a in db.scalars(select(Admin).order_by(Admin.username))]


@router.post("/users", status_code=201)
def add_user(body: NewAdminIn, request: Request, _=Depends(require_admin), db=Depends(get_db)):
    _check_password(request, body.password, "password")
    if db.scalar(select(Admin).where(Admin.username == body.username)):
        raise ApiError(400, "VALIDATION_ERROR", field="username")
    a = Admin(username=body.username, password_hash=auth.hash_password(body.password), is_active=True, created_at=utcnow())
    db.add(a)
    db.commit()
    return _user_json(a)


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: AdminPatchIn, request: Request, ctx=Depends(require_admin), db=Depends(get_db)):
    a = db.get(Admin, user_id)
    if a is None:
        raise ApiError(404, "NOT_FOUND")
    if body.is_active is False and a.id == ctx[1].id:
        raise ApiError(400, "VALIDATION_ERROR", field="is_active")  # you cannot disable yourself
    if body.password is not None:
        _check_password(request, body.password, "password")
        a.password_hash = auth.hash_password(body.password)
        auth.end_all_sessions(db, a.id)
    if body.is_active is not None:
        a.is_active = body.is_active
        if not body.is_active:
            auth.end_all_sessions(db, a.id)
    db.commit()
    return _user_json(a)
