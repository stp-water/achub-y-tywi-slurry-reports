"""Turn database rows into the JSON shapes described in docs/api-spec.md."""
from sqlalchemy import select

from .i18n import sign_label
from .models import Report
from .timeutil import iso


def summary(r: Report) -> dict:
    cp = (r.flags_json or {}).get("closed_period") or {}
    return {
        "id": r.id, "reference": r.reference, "status": r.status, "received_at": iso(r.received_at),
        "event_time": iso(r.event_time), "lat": r.lat, "lng": r.lng, "signs": r.sign_codes,
        "photo_count": len(r.photos), "still_happening": r.still_happening,
        "weather_status": r.weather_status, "closed_period_may_apply": bool(cp.get("may_apply")),
        "operational_catchment": r.operational_catchment, "merge_group_id": r.merge_group_id,
    }


def detail(db, r: Report) -> dict:
    group = None
    if r.merge_group_id:
        ids = db.scalars(select(Report.id).where(Report.merge_group_id == r.merge_group_id).order_by(Report.event_time)).all()
        group = {"id": r.merge_group_id, "report_ids": list(ids)}
    return {
        "id": r.id, "reference": r.reference, "status": r.status,
        "status_changed_at": iso(r.status_changed_at), "status_changed_by": r.status_changed_by,
        "received_at": iso(r.received_at), "observed_at": iso(r.observed_at), "device_time": iso(r.device_time),
        "event_time": iso(r.event_time),
        "location": {"lat": r.lat, "lng": r.lng, "source": r.location_source, "accuracy_m": r.accuracy_m},
        "site_location": {"lat": r.site_lat, "lng": r.site_lng} if r.site_lat is not None else None,
        "signs": [{"code": c, "label": sign_label(c)} for c in r.sign_codes],
        "still_happening": r.still_happening, "comments": r.comments,
        "photos": [{"id": p.id, "url": f"/api/admin/photos/{p.id}", "width": p.width, "height": p.height} for p in r.photos],
        "weather": {"status": r.weather_status, **(r.weather_json or {})},
        "river_level": {"status": r.river_level_status, **(r.river_level_json or {})},
        "place": {
            "status": r.place_status, "grid_ref": r.grid_ref,
            "catchment": {"operational_catchment": r.operational_catchment, "water_body_id": r.water_body_id,
                          "water_body_name": r.water_body_name},
            "watercourse": {"name": r.watercourse_name, "os_river_id": r.os_river_id,
                            "distance_m": r.watercourse_distance_m},
        },
        "flags": r.flags_json or {},
        "merge_group": group,
        "email_status": r.email_status,
        "personal_data_cleared_at": iso(r.personal_data_cleared_at),
    }
