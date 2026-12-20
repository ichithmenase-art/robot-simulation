"""Fetch and convert JNNCE OpenStreetMap Overpass data into jnnce_campus.geojson."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_QUERY = """[out:json][timeout:25];
(
  way["highway"](13.9625, 75.5740, 13.9705, 75.5835);
  way["building"](13.9625, 75.5740, 13.9705, 75.5835);
  relation["building"](13.9625, 75.5740, 13.9705, 75.5835);
  way["amenity"="college"](13.9625, 75.5740, 13.9705, 75.5835);
  way["leisure"](13.9625, 75.5740, 13.9705, 75.5835);
);
out body;
>;
out skel qt;"""


def overpass_to_geojson(osm_data: Dict[str, Any]) -> Dict[str, Any]:
    """Convert Overpass JSON elements into a GeoJSON FeatureCollection."""
    nodes: Dict[int, List[float]] = {}
    for el in osm_data.get("elements", []):
        if el.get("type") == "node":
            nodes[el["id"]] = [el["lon"], el["lat"]]

    features: List[Dict[str, Any]] = []
    for el in osm_data.get("elements", []):
        if el.get("type") != "way":
            continue
        tags = el.get("tags", {})
        coords = [nodes[nid] for nid in el.get("nodes", []) if nid in nodes]
        if len(coords) < 2:
            continue

        is_closed = len(coords) >= 4 and coords[0] == coords[-1]
        is_area = ("building" in tags or "leisure" in tags or tags.get("amenity") == "college") and is_closed

        geom = (
            {"type": "Polygon", "coordinates": [coords]}
            if is_area
            else {"type": "LineString", "coordinates": coords}
        )
        features.append({
            "type": "Feature",
            "id": f"way/{el['id']}",
            "properties": tags,
            "geometry": geom,
        })

    return {"type": "FeatureCollection", "features": features}


def fetch_and_save(output_path: Path) -> int:
    data = urllib.parse.urlencode({"data": OVERPASS_QUERY}).encode("utf-8")
    req = urllib.request.Request(OVERPASS_URL, data=data, headers={"User-Agent": "ROBO-KANNADALLI/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        osm_json = json.loads(resp.read().decode("utf-8"))
    geojson = overpass_to_geojson(osm_json)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(geojson, indent=2), encoding="utf-8")
    return len(geojson["features"])


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "jnnce_campus.geojson"
    count = fetch_and_save(out)
    print(f"Saved {count} GeoJSON features to {out}")
