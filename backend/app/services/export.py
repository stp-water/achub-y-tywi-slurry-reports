"""CSV and GeoJSON exports for ArcGIS Online (Esri: CSV with lat/long columns and
GeoJSON can both be published as hosted feature layers)."""
import csv
import io

from ..i18n import all_sign_codes, load
from ..timeutil import iso

COLUMNS = ["id", "reference", "received_at", "observed_at", "event_time", "latitude", "longitude",
           "location_source", "accuracy_m", "site_latitude", "site_longitude", *all_sign_codes(), "signs",
           "still_happening", "comments", "rainfall_mm", "rain_gauge", "weather_status", "river_level_m",
           "river_trend", "river_station", "grid_ref", "operational_catchment", "water_body_id", "water_body_name",
           "watercourse_name", "watercourse_distance_m", "closed_period_may_apply", "merge_group_id", "status",
           "photo_count"]


def row(r) -> dict:
    codes = set(r.sign_codes)
    w = r.weather_json if r.weather_status == "ok" else {}
    rl = r.river_level_json if r.river_level_status == "ok" else {}
    cp = (r.flags_json or {}).get("closed_period") or {}
    out = {
        "id": r.id, "reference": r.reference, "received_at": iso(r.received_at), "observed_at": iso(r.observed_at),
        "event_time": iso(r.event_time), "latitude": r.lat, "longitude": r.lng, "location_source": r.location_source,
        "accuracy_m": r.accuracy_m, "site_latitude": r.site_lat, "site_longitude": r.site_lng,
        "signs": ";".join(sorted(codes)), "still_happening": r.still_happening, "comments": r.comments,
        "rainfall_mm": w.get("rainfall_mm"), "rain_gauge": w.get("gauge_name"), "weather_status": r.weather_status,
        "river_level_m": rl.get("level_m"), "river_trend": rl.get("trend"), "river_station": rl.get("station_name"),
        "grid_ref": r.grid_ref, "operational_catchment": r.operational_catchment, "water_body_id": r.water_body_id,
        "water_body_name": r.water_body_name, "watercourse_name": r.watercourse_name,
        "watercourse_distance_m": r.watercourse_distance_m, "closed_period_may_apply": int(bool(cp.get("may_apply"))),
        "merge_group_id": r.merge_group_id, "status": r.status, "photo_count": len(r.photos),
    }
    for c in all_sign_codes():
        out[c] = int(c in codes)
    return out


def _safe_cell(v):
    """Stop spreadsheets treating text as a formula (CSV injection)."""
    if v is None:
        return ""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def to_csv(reports) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, extrasaction="ignore")
    w.writeheader()
    for r in reports:
        w.writerow({k: _safe_cell(v) for k, v in row(r).items()})
    a = load("en")["attribution"]
    buf.write(f"\n# {a['nrw']}\n# {a['os']}\n")
    return buf.getvalue()


def to_geojson(reports) -> dict:
    a = load("en")["attribution"]
    return {
        "type": "FeatureCollection",
        "attribution": [a["nrw"], a["os"]],
        "features": [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [r.lng, r.lat]}, "properties": row(r)}
            for r in reports
        ],
    }
