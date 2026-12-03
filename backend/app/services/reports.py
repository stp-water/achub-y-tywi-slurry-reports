"""Saving a report and adding context to it.

Order matters: the report is saved FIRST. Every later step is wrapped so that a
failure only marks that one field "not_available". A report is never lost.
"""
import logging
import secrets

from sqlalchemy import select

from ..models import ClosedPeriod, Exemption, Photo, Report, ReportSign
from ..timeutil import uk_local, utcnow
from . import flags, merge
from .email import build_report_email

log = logging.getLogger("ayt")
_REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I


def new_reference(db) -> str:
    while True:
        ref = "AYT-" + "".join(secrets.choice(_REF_ALPHABET) for _ in range(5))
        if db.scalar(select(Report.id).where(Report.reference == ref)) is None:
            return ref


def create(db, data, saved_photos, settings, place_lookup) -> Report:
    from ..timeutil import to_utc_naive
    now = utcnow()
    observed = to_utc_naive(data.observed_at) if data.observed_at else None
    report = Report(
        reference=new_reference(db), client_submission_id=str(data.client_submission_id), received_at=now,
        observed_at=observed, device_time=to_utc_naive(data.device_time) if data.device_time else None,
        event_time=observed or now, lat=data.location.lat, lng=data.location.lng,
        location_source=data.location.source, accuracy_m=data.location.accuracy_m,
        site_lat=data.site_location.lat if data.site_location else None,
        site_lng=data.site_location.lng if data.site_location else None,
        still_happening=data.still_happening, comments=data.comments,
        weather_status="pending" if settings.weather_enabled else "not_available",
        river_level_status="pending" if settings.river_level_enabled else "not_available",
    )
    report.signs = [ReportSign(code=c) for c in data.signs]
    report.photos = [Photo(file_name=p.file_name, width=p.width, height=p.height, size_bytes=p.size_bytes,
                           sha256=p.sha256, created_at=now) for p in saved_photos]
    db.add(report)
    db.commit()  # <- the report is safe from here on

    _safe(db, report, "flags", lambda: _add_flags(db, report))
    _safe(db, report, "place", lambda: _add_place(report, place_lookup))
    if settings.merge_enabled:
        _safe(db, report, "merge", lambda: merge.assign_group(db, report, settings.merge_distance_m, settings.merge_window_hours))
    return report


def _safe(db, report, step, fn):
    try:
        fn()
        db.commit()
    except Exception:  # noqa: BLE001 - a failed extra step must never lose the report
        log.exception("Step %s failed for report %s", step, report.id)
        db.rollback()
        if step == "place":
            report.place_status = "not_available"
            db.commit()


def _add_flags(db, report):
    day = uk_local(report.event_time).date()
    report.flags_json = flags.closed_period_flag(day, db.scalars(select(ClosedPeriod)).all(), db.scalars(select(Exemption)).all())


def _add_place(report, place_lookup):
    info = place_lookup.lookup(report.lat, report.lng)
    for k, v in info.items():
        setattr(report, k, v)
    report.place_status = "ok" if place_lookup.has_data else "not_available"


def enrich_and_notify(session_factory, report_id: str, settings, nrw_client, email_sender) -> None:
    """Runs in the background after the reporter has had their confirmation."""
    with session_factory() as db:
        report = db.get(Report, report_id)
        if report is None:
            return
        if settings.weather_enabled:
            try:
                w = nrw_client.rainfall(report.lat, report.lng, report.event_time, settings.weather_window_hours, settings.weather_max_gauge_km) if nrw_client else None
                report.weather_json, report.weather_status = w, ("ok" if w else "not_available")
            except Exception:  # noqa: BLE001
                log.exception("Rainfall lookup failed for %s", report_id)
                report.weather_json, report.weather_status = None, "not_available"
            db.commit()
        if settings.river_level_enabled:
            try:
                rl = nrw_client.river_level(report.lat, report.lng, report.event_time, settings.river_max_gauge_km) if nrw_client else None
                report.river_level_json, report.river_level_status = rl, ("ok" if rl else "not_available")
            except Exception:  # noqa: BLE001
                log.exception("River level lookup failed for %s", report_id)
                report.river_level_json, report.river_level_status = None, "not_available"
            db.commit()
        try:
            email_sender.send(build_report_email(report, settings))
            report.email_status = "sent"
        except Exception as exc:  # noqa: BLE001
            log.warning("Email not sent for %s: %s", report_id, exc)
            report.email_status = "failed"
        db.commit()
