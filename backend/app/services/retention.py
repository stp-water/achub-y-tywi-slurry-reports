"""Automatic clean-up (OPEN DECISION 2). Does nothing unless RETENTION_ENABLED=true.

Proposal awaiting the data controller's approval:
- photos and free-text comments removed after RETENTION_PERSONAL_DAYS
- NRW rainfall and river-level values removed after RETENTION_WEATHER_DAYS
  (NRW: data "should not be stored for more than 1 calendar year")
- the rest of the report is kept for statistics.
"""
import logging
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

from ..models import Photo, Report
from ..settings import Settings
from ..timeutil import utcnow

log = logging.getLogger("ayt")


def run(db, settings: Settings) -> dict:
    if not settings.retention_enabled:
        return {"enabled": False}
    now = utcnow()
    personal_cutoff = now - timedelta(days=settings.retention_personal_days)
    weather_cutoff = now - timedelta(days=settings.retention_weather_days)
    cleared_personal = cleared_weather = 0

    for r in db.scalars(select(Report).where(Report.received_at < personal_cutoff, Report.personal_data_cleared_at.is_(None))):
        for p in list(r.photos):
            Path(settings.photo_dir, p.file_name).unlink(missing_ok=True)
            db.delete(p)
        r.comments = None
        r.personal_data_cleared_at = now
        cleared_personal += 1

    for r in db.scalars(select(Report).where(Report.received_at < weather_cutoff)):
        changed = False
        if r.weather_json is not None:
            r.weather_json, r.weather_status, changed = None, "expired", True
        if r.river_level_json is not None:
            r.river_level_json, r.river_level_status, changed = None, "expired", True
        cleared_weather += changed

    db.commit()
    log.info("Retention: cleared personal data on %d reports, weather on %d", cleared_personal, cleared_weather)
    return {"enabled": True, "personal_cleared": cleared_personal, "weather_cleared": cleared_weather}
