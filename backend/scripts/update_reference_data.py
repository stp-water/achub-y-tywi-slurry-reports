"""Rebuild the local reference files used for place context.

Run every six months (OS Open Rivers is updated every six months), from the
backend folder:   python -m scripts.update_reference_data

Sources (all free; checked 3 Dec 2026):
- NRW WFD Operational Catchments Cycle 2 and WFD River Waterbody Catchments
  Cycle 1, from DataMapWales (Open Government Licence).
- OS Open Rivers (OS OpenData, "free to use for everyone").

The area kept is the Tywi operational catchment (C060009) plus a 5 km margin,
so the files stay small.
"""
import io
import json
import re
import sqlite3
import struct
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from pyproj import Transformer
from shapely import wkb
from shapely.geometry import mapping, shape
from shapely.ops import transform

from app.settings import Settings

WFS = "https://datamap.gov.wales/geoserver/ows?service=WFS&version=2.0.0&request=GetFeature&outputFormat=application/json&srsName=EPSG:27700&typeNames="
OP_LAYER = "inspire-nrw:NRW_WFD_OPERATIONAL_CATCHMENTS_C2"
WB_LAYER = "inspire-nrw:NRW_WFD_RIVERCATCHMENT_C1"
OS_RIVERS_GPKG = "https://api.os.uk/downloads/v1/products/OpenRivers/downloads?area=GB&format=GeoPackage&redirect"
TYWI_OPCAT_ID = "C060009"
MARGIN_M = 5000
UA = {"User-Agent": "AchubYTywi-SlurryReports/0.1 (reference data update)"}


def fetch(url: str, timeout=300) -> bytes:
    # Only the fixed https:// addresses above are ever fetched (no file:// or other schemes).
    if not url.startswith("https://"):
        raise ValueError("Only https:// downloads are allowed")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310
        return r.read()


def wfs(layer: str, extra: str = "") -> dict:
    return json.loads(fetch(WFS + layer + extra).decode("utf-8-sig"))


def gpkg_geometry(blob: bytes):
    """GeoPackage geometry = small header + standard WKB."""
    flags = blob[3]
    envelope = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(flags >> 1) & 0x07]
    return wkb.loads(blob[8 + envelope:])


def main() -> int:
    out_dir = Settings().reference_data_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Downloading NRW operational catchments…")
    ops = wfs(OP_LAYER)
    tywi = next((shape(f["geometry"]) for f in ops["features"] if f["properties"]["OpCatID"].strip() == TYWI_OPCAT_ID), None)
    if tywi is None:
        print("Could not find the Tywi operational catchment. Stopping.")
        return 1
    area = tywi.buffer(MARGIN_M)
    minx, miny, maxx, maxy = area.bounds

    features = []
    for f in ops["features"]:
        g = shape(f["geometry"])
        if g.intersects(area):
            features.append({"type": "Feature", "geometry": mapping(g.simplify(5)),
                             "properties": {"layer": "operational_catchment", "id": f["properties"]["OpCatID"].strip(),
                                            "name": f["properties"]["OpCatName"].strip()}})

    print("Downloading NRW river water-body catchments…")
    wbs = wfs(WB_LAYER, f"&bbox={minx},{miny},{maxx},{maxy},urn:ogc:def:crs:EPSG::27700")
    for f in wbs["features"]:
        g = shape(f["geometry"])
        if g.intersects(area):
            features.append({"type": "Feature", "geometry": mapping(g.simplify(5)),
                             "properties": {"layer": "water_body", "id": str(f["properties"].get("EA_WB_ID", "")).strip(),
                                            "name": str(f["properties"].get("NAME", "")).strip()}})
    (out_dir / "catchments.geojson").write_text(json.dumps({"type": "FeatureCollection", "crs": "EPSG:27700",
                                                            "features": features}), encoding="utf-8")
    print(f"  saved {len(features)} catchment shapes")

    print("Downloading OS Open Rivers (about 50 MB)…")
    zdata = fetch(OS_RIVERS_GPKG, timeout=900)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(io.BytesIO(zdata)) as z:
        name = next(n for n in z.namelist() if n.endswith(".gpkg"))
        path = Path(tmp) / "rivers.gpkg"
        path.write_bytes(z.read(name))
        con = sqlite3.connect(path)
        table = con.execute("SELECT table_name FROM gpkg_contents WHERE table_name LIKE '%watercourse_link%'").fetchone()[0]
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]
        geom_col = con.execute("SELECT column_name FROM gpkg_geometry_columns WHERE table_name=?", (table,)).fetchone()[0]
        name_col = "name1" if "name1" in cols else ("watercourse_name" if "watercourse_name" in cols else None)
        id_col = "id" if "id" in cols else ("identifier" if "identifier" in cols else cols[0])
        # Table and column names come from the downloaded file, so only plain names are accepted.
        for ident in (table, geom_col, id_col, name_col or "x"):
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident):
                raise ValueError(f"Unexpected name in OS Open Rivers file: {ident!r}")
        rivers = []
        name_expr = f'"{name_col}"' if name_col else "NULL"
        # Names were checked just above, so building the query from them is safe.
        sql = f'SELECT "{geom_col}", {name_expr}, "{id_col}" FROM "{table}"'  # nosec B608
        for blob, nm, rid in con.execute(sql):
            g = gpkg_geometry(blob)
            gx0, gy0, gx1, gy1 = g.bounds
            if gx1 < minx or gx0 > maxx or gy1 < miny or gy0 > maxy or not g.intersects(area):
                continue
            rivers.append({"type": "Feature", "geometry": mapping(g.simplify(2)),
                           "properties": {"name": nm, "id": str(rid)}})
        con.close()
    (out_dir / "rivers.geojson").write_text(json.dumps({"type": "FeatureCollection", "crs": "EPSG:27700",
                                                        "features": rivers}), encoding="utf-8")
    print(f"  saved {len(rivers)} watercourse links")
    print("Done. Restart the backend to load the new files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
