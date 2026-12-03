"""NRW "River level, Rainfall and Sea Data API" (Open Government Licence).

Endpoints (from the NRW API portal, checked 3 Dec 2026):
  GET {base}/api/StationData/byLocation?distance={metres}&lat={lat}&lon={lon}
  GET {base}/api/StationData/historical?location={station}&parameter={parameter}
Key header: Ocp-Apim-Subscription-Key

NRW says this data is unverified. Its metadata also says it should not be stored
for more than one calendar year, so the retention job removes it after
RETENTION_WEATHER_DAYS.

NOT YET TESTED AGAINST THE LIVE API (no key supplied). The field names below
follow NRW's published documentation. Telling rainfall stations from
river-level stations, and the exact meaning of rainfall readings (assumed to be
totals per reading interval), must be confirmed with a real key before launch.
"""
import logging
from datetime import datetime, timedelta

import httpx

from ..timeutil import iso, to_utc_naive
from .geo import distance_m

log = logging.getLogger("ayt")
SOURCE = "Natural Resources Wales"


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _parse_time(v) -> datetime | None:
    if not v:
        return None
    try:
        return to_utc_naive(datetime.fromisoformat(str(v).replace("Z", "+00:00")))
    except ValueError:
        return None


def _kind(station: dict, param: dict) -> str | None:
    """Decide if a parameter is rainfall or river level from its names and units."""
    text = " ".join(str(x) for x in (param.get("paramNameEN"), station.get("TitleEN"), param.get("TitleEN")) if x).lower()
    units = str(param.get("units", "")).strip().lower()
    if "rain" in text or units == "mm":
        return "rainfall"
    if ("level" in text or units == "m") and "tid" not in text and "sea" not in text:
        return "river_level"
    return None


class NrwClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 10.0, transport=None):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._client = httpx.Client(timeout=timeout, transport=transport,
                                    headers={"Ocp-Apim-Subscription-Key": api_key,
                                             "User-Agent": "AchubYTywi-SlurryReports/0.1"})

    def stations_near(self, lat: float, lng: float, radius_m: float) -> list[dict]:
        r = self._client.get(f"{self.base_url}/api/StationData/byLocation",
                             params={"distance": int(radius_m), "lat": lat, "lon": lng})
        r.raise_for_status()
        data = r.json()
        return data.get("features", data) if isinstance(data, dict) else data

    def history(self, location, parameter) -> list[dict]:
        r = self._client.get(f"{self.base_url}/api/StationData/historical",
                             params={"location": location, "parameter": parameter})
        r.raise_for_status()
        data = r.json()
        if isinstance(data, dict):
            props = data.get("properties", data)
            return props.get("parameterReadings") or props.get("readings") or props.get("values") or []
        return data

    # ---- helpers used by the report pipeline ----

    def _candidates(self, lat, lng, radius_m, kind):
        out = []
        for feat in self.stations_near(lat, lng, radius_m):
            station = feat.get("properties", feat)
            coords = (feat.get("geometry") or {}).get("coordinates")
            for param in station.get("parameters") or [station]:
                if _kind(station, param) != kind:
                    continue
                if coords:
                    s_lng, s_lat = float(coords[0]), float(coords[1])
                    dist = distance_m(lat, lng, s_lat, s_lng)
                else:
                    dist = None
                out.append((dist if dist is not None else radius_m, station, param))
        out.sort(key=lambda x: x[0])
        return out

    def _readings(self, station, param, start: datetime, end: datetime):
        rows = []
        for r in self.history(station.get("Location"), param.get("Parameter")):
            t, v = _parse_time(r.get("time") or r.get("Time")), _num(r.get("Value", r.get("value")))
            if t is not None and v is not None and start < t <= end:
                rows.append((t, v))
        rows.sort()
        return rows

    def rainfall(self, lat, lng, event_time: datetime, window_hours: int, max_km: float) -> dict | None:
        start = event_time - timedelta(hours=window_hours)
        for dist, station, param in self._candidates(lat, lng, max_km * 1000, "rainfall"):
            rows = self._readings(station, param, start, event_time)
            if not rows:
                continue
            return {"source": SOURCE, "gauge_name": station.get("NameEN"), "gauge_id": station.get("Location"),
                    "distance_km": round(dist / 1000, 1), "window_hours": window_hours,
                    "rainfall_mm": round(sum(v for _, v in rows), 1), "readings_count": len(rows),
                    "first_reading": iso(rows[0][0]), "last_reading": iso(rows[-1][0]),
                    "units": param.get("units"), "unverified_data": True}
        return None

    def river_level(self, lat, lng, event_time: datetime, max_km: float) -> dict | None:
        start = event_time - timedelta(hours=6)
        for dist, station, param in self._candidates(lat, lng, max_km * 1000, "river_level"):
            rows = self._readings(station, param, start, event_time)
            if not rows:
                continue
            last_t, last_v = rows[-1]
            trend = "steady"
            if len(rows) >= 2:
                # compare with the reading about 1 hour earlier
                earlier = [v for t, v in rows if t <= last_t - timedelta(minutes=45)]
                base = earlier[-1] if earlier else rows[0][1]
                change = last_v - base
                trend = "rising" if change > 0.02 else "falling" if change < -0.02 else "steady"
            return {"source": SOURCE, "station_name": station.get("NameEN"), "station_id": station.get("Location"),
                    "distance_km": round(dist / 1000, 1), "level_m": round(last_v, 3), "trend": trend,
                    "reading_time": iso(last_t), "units": param.get("units"), "unverified_data": True}
        return None
