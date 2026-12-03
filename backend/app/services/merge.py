"""Link repeated reports of the same event into a group (never deletes anything).

OPEN DECISION 11: the distance and time window are settings, and merging is
switched off until the rule is approved.
"""
from datetime import timedelta

from sqlalchemy import select

from ..models import MergeGroup, Report
from ..timeutil import utcnow
from .geo import distance_m


def assign_group(db, report: Report, distance_limit_m: float, window_hours: float) -> str | None:
    window = timedelta(hours=window_hours)
    candidates = db.scalars(
        select(Report).where(
            Report.id != report.id,
            Report.event_time >= report.event_time - window,
            Report.event_time <= report.event_time + window,
        )
    ).all()
    near = [c for c in candidates if distance_m(report.lat, report.lng, c.lat, c.lng) <= distance_limit_m]
    if not near:
        return None
    group_id = next((c.merge_group_id for c in near if c.merge_group_id), None)
    if group_id is None:
        group = MergeGroup(created_at=utcnow())
        db.add(group)
        db.flush()
        group_id = group.id
    for c in near:
        if c.merge_group_id is None:
            c.merge_group_id = group_id
    report.merge_group_id = group_id
    return group_id
