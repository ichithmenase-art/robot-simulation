"""Local flat-earth GPS-to-meters projection centered on the JNNCE campus pin."""

from __future__ import annotations

import math
from typing import Tuple

# JNNCE (Jawaharlal Nehru New College of Engineering, Savlanga Rd, Shivamogga)
ORIGIN_LAT: float = 13.9665
ORIGIN_LON: float = 75.5789

METERS_PER_DEG_LAT: float = 111132.0


def meters_per_deg_lon(origin_lat: float = ORIGIN_LAT) -> float:
    """Return longitudinal meters per degree at the given origin latitude."""
    return 111320.0 * math.cos(math.radians(origin_lat))


def gps_to_local(
    lat: float,
    lon: float,
    origin_lat: float = ORIGIN_LAT,
    origin_lon: float = ORIGIN_LON,
) -> Tuple[float, float]:
    """Convert GPS (lat, lon) to local meters (x = East/West, y = North/South)."""
    x = (lon - origin_lon) * meters_per_deg_lon(origin_lat)
    y = (lat - origin_lat) * METERS_PER_DEG_LAT
    return (x, y)


def local_to_gps(
    x: float,
    y: float,
    origin_lat: float = ORIGIN_LAT,
    origin_lon: float = ORIGIN_LON,
) -> Tuple[float, float]:
    """Convert local meters (x = East, y = North) back to (lat, lon)."""
    lat = origin_lat + (y / METERS_PER_DEG_LAT)
    lon = origin_lon + (x / meters_per_deg_lon(origin_lat))
    return (lat, lon)
