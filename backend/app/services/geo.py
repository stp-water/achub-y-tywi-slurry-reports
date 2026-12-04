"""Small geography helpers that need no outside service."""
import math

from pyproj import Transformer

_TO_BNG = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)

# 100 km squares of the British National Grid (OS letters)
_LETTERS = "ABCDEFGHJKLMNOPQRSTUVWXYZ"  # no I


def to_bng(lat: float, lng: float) -> tuple[float, float]:
    """Latitude/longitude (WGS84) to British National Grid easting/northing (metres)."""
    return _TO_BNG.transform(lng, lat)


def grid_ref(lat: float, lng: float, digits: int = 8) -> str | None:
    """OS grid reference such as 'SN 4512 2034' (8 digits = 10 m precision)."""
    e, n = to_bng(lat, lng)
    if not (0 <= e < 700_000 and 0 <= n < 1_300_000):
        return None
    e100k, n100k = int(e // 100_000), int(n // 100_000)
    l1 = (19 - n100k) - (19 - n100k) % 5 + (e100k + 10) // 5
    l2 = (19 - n100k) * 5 % 25 + e100k % 5
    letters = _LETTERS[l1] + _LETTERS[l2]
    half = digits // 2
    scale = 10 ** (5 - half)
    ee = int((e % 100_000) // scale)
    nn = int((n % 100_000) // scale)
    return f"{letters} {ee:0{half}d} {nn:0{half}d}"


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in metres (haversine formula)."""
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
