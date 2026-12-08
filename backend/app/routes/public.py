"""Public endpoints: the form's text and settings, and sending a report."""
import json
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import select

from ..deps import client_ip, get_db
from ..errors import ApiError
from ..i18n import load, pick
from ..models import Report
from ..schemas import ReportIn
from ..services import photos as photo_service
from ..services import reports as report_service
from ..timeutil import to_utc_naive, utcnow

router = APIRouter(prefix="/api")

# NRW's own page in each language (both checked: the Welsh one is ?lang=cy).
NRW_URLS = {"en": "https://naturalresources.wales/about-us/contact-us/report-an-incident/?lang=en",
            "cy": "https://naturalresources.wales/about-us/contact-us/report-an-incident/?lang=cy"}
NRW_HOTLINE = "0300 065 3000"


@router.get("/config/public")
def public_config(request: Request, lang: str = "en"):
    s = request.app.state.settings
    lang = pick(lang)
    t = load(lang)
    return {
        "lang": lang,
        "signs": t["signs"], "text": t["text"], "errors": t["errors"], "attribution": t["attribution"],
        "flags": t["flags"], "admin": t["admin"],  # admin page wording (not secret)
        "nrw": {"url": NRW_URLS[lang], "hotline": NRW_HOTLINE, "hours": "24 hours"},
        "privacy_url": s.privacy_url or None,
        "limits": {"max_photos": s.max_photos, "max_photo_mb": s.max_photo_mb,
                   "photo_max_edge_px": s.photo_max_edge_px, "comments_max_chars": s.comments_max_chars},
    }


def _confirmation(report: Report, lang: str = "en") -> dict:
    return {"id": report.id, "reference": report.reference, "message": load(lang)["text"]["confirmation"]}


@router.post("/reports", status_code=201)
def create_report(request: Request, background: BackgroundTasks, report: str = Form(...),
                  photos: list[UploadFile] = File(default=[]), db=Depends(get_db), lang: str = "en"):
    s = request.app.state.settings
    lang = pick(lang)

    wait = request.app.state.report_limiter.check(client_ip(request))
    if wait is not None:
        raise ApiError(429, "RATE_LIMITED", headers={"Retry-After": str(wait)})

    # 1. Read and check the report data
    try:
        raw = json.loads(report)
    except json.JSONDecodeError:
        raise ApiError(400, "VALIDATION_ERROR", field="report")
    if not isinstance(raw, dict):
        raise ApiError(400, "VALIDATION_ERROR", field="report")
    if not raw.get("location"):
        raise ApiError(400, "LOCATION_REQUIRED", field="location")
    try:
        data = ReportIn.model_validate(raw)
    except ValidationError as exc:
        loc = [str(p) for p in exc.errors()[0]["loc"]]
        if loc and loc[0] == "location":
            raise ApiError(400, "LOCATION_REQUIRED", field="location")
        raise ApiError(400, "VALIDATION_ERROR", field=".".join(loc))
    if data.comments and len(data.comments) > s.comments_max_chars:
        raise ApiError(400, "VALIDATION_ERROR", field="comments")
    if data.observed_at and to_utc_naive(data.observed_at) > utcnow() + timedelta(minutes=10):
        raise ApiError(400, "VALIDATION_ERROR", field="observed_at")

    # 2. Same submission sent again (e.g. after a dropped connection)? Return the first result.
    existing = db.scalar(select(Report).where(Report.client_submission_id == str(data.client_submission_id)))
    if existing is not None:
        return JSONResponse(_confirmation(existing, lang), status_code=200)

    # 3. Photos
    photos = [p for p in photos if p.filename or p.size]
    if len(photos) > s.max_photos:
        raise ApiError(400, "TOO_MANY_PHOTOS", field="photos", max=s.max_photos)
    max_bytes = int(s.max_photo_mb * 1024 * 1024)
    saved = []
    for upload in photos:
        raw_bytes = upload.file.read(max_bytes + 1)
        saved.append(photo_service.process_and_save(raw_bytes, s.photo_dir, s.photo_max_edge_px, max_bytes))

    # 4. Save, then add context and email in the background
    new = report_service.create(db, data, saved, s, request.app.state.place_lookup)
    background.add_task(report_service.enrich_and_notify, request.app.state.SessionLocal, new.id, s,
                        request.app.state.nrw_client, request.app.state.email_sender)
    return _confirmation(new, lang)
