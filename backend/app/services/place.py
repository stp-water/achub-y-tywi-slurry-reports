"""Place context from local reference files (no outside service per report).

- catchments.geojson : NRW WFD operational catchments + river water-body
  catchments (Open Government Licence, from DataMapWales)
- rivers.geojson     : OS Open Rivers watercourse links (OS OpenData)

Both files are made by scripts/update_reference_data.py and are stored in
British National Grid coordinates (EPSG:27700) so distances are in metres.
If a file is missing, that part is simply marked "not available".
"""
import json
import logging
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.strtree import STRtree

from .geo import grid_ref, to_bng

log = logging.getLogger("ayt")
MAX_WATERCOURSE_M = 2000  # beyond this, don't name a watercourse


class PlaceLookup:
    def __init__(self, reference_dir: Path):
        self.op_catchments: list = []     # (geometry, name)
        self.water_bodies: list = []      # (geometry, id, name)
        self.rivers: list = []            # (geometry, name, id)
        self._river_tree = None
        self._load(reference_dir)

    def _load(self, ref: Path) -> None:
        cat_file, riv_file = ref / "catchments.geojson", ref / "rivers.geojson"
        if cat_file.exists():
            data = json.loads(cat_file.read_text(encoding="utf-8"))
            for f in data["features"]:
                p, g = f["properties"], shape(f["geometry"])
                if p.get("layer") == "operational_catchment":
                    self.op_catchments.append((g, p.get("name")))
                elif p.get("layer") == "water_body":
                    self.water_bodies.append((g, p.get("id"), p.get("name")))
        if riv_file.exists():
            data = json.loads(riv_file.read_text(encoding="utf-8"))
            for f in data["features"]:
                p = f["properties"]
                self.rivers.append((shape(f["geometry"]), p.get("name"), p.get("id")))
            if self.rivers:
                self._river_tree = STRtree([r[0] for r in self.rivers])
        log.info("Reference data: %d operational catchments, %d water bodies, %d river links",
                 len(self.op_catchments), len(self.water_bodies), len(self.rivers))

    @property
    def has_data(self) -> bool:
        return bool(self.op_catchments or self.water_bodies or self.rivers)

    def lookup(self, lat: float, lng: float) -> dict:
        e, n = to_bng(lat, lng)
        pt = Point(e, n)
        result = {"grid_ref": grid_ref(lat, lng), "operational_catchment": None, "water_body_id": None,
                  "water_body_name": None, "watercourse_name": None, "os_river_id": None, "watercourse_distance_m": None}
        for g, name in self.op_catchments:
            if g.covers(pt):
                result["operational_catchment"] = name
                break
        for g, wb_id, name in self.water_bodies:
            if g.covers(pt):
                result["water_body_id"], result["water_body_name"] = wb_id, name
                break
        if self._river_tree is not None:
            idx = self._river_tree.nearest(pt)
            geom, name, rid = self.rivers[int(idx)]
            d = geom.distance(pt)
            if d <= MAX_WATERCOURSE_M:
                result["watercourse_name"] = name or "Unnamed watercourse"
                result["os_river_id"] = rid
                result["watercourse_distance_m"] = round(d)
        return result
