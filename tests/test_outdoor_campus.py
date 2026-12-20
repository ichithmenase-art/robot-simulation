"""Tests for JNNCE Outdoor Campus projection, road-graph A*, building obstacles, and API."""

import math

from fastapi.testclient import TestClient

from backend.geo_projection import ORIGIN_LAT, ORIGIN_LON, gps_to_local, local_to_gps, meters_per_deg_lon
from backend.outdoor_campus import CampusMap, OutdoorCampusSimulator
from backend.web_server import app


def test_geo_projection_origin_and_axes():
    x0, y0 = gps_to_local(ORIGIN_LAT, ORIGIN_LON)
    assert math.isclose(x0, 0.0, abs_tol=1e-6)
    assert math.isclose(y0, 0.0, abs_tol=1e-6)

    # Moving North (+lat) increases +Y; moving East (+lon) increases +X
    x_ne, y_ne = gps_to_local(ORIGIN_LAT + 0.001, ORIGIN_LON + 0.001)
    assert y_ne > 110.0
    assert x_ne > 100.0
    assert math.isclose(meters_per_deg_lon(ORIGIN_LAT), 111320.0 * math.cos(math.radians(ORIGIN_LAT)))

    lat_rt, lon_rt = local_to_gps(x_ne, y_ne)
    assert math.isclose(lat_rt, ORIGIN_LAT + 0.001, abs_tol=1e-7)
    assert math.isclose(lon_rt, ORIGIN_LON + 0.001, abs_tol=1e-7)


def test_campus_map_and_building_obstacles():
    cmap = CampusMap()
    assert len(cmap.roads) > 0
    assert len(cmap.buildings) > 0
    assert cmap.waypoints["main_gate"]["x"] == 0.0
    assert cmap.waypoints["main_gate"]["y"] == 0.0

    # Admin Block is centered at (-36, 95) -> must be a solid obstacle
    assert cmap.collides_building(-36.0, 95.0) is True
    # Main Gate (0, 0) on the road is clear
    assert cmap.collides_building(0.0, 0.0) is False


def test_outdoor_astar_and_robot_navigation():
    sim = OutdoorCampusSimulator()
    assert sim.x == 0.0 and sim.y == 0.0
    assert sim.heading_deg == 90.0  # North (+Y) up

    for dest_id in ("cse_block", "central_library", "canteen"):
        sim.reset()
        assert sim.navigate_to_waypoint(dest_id) is True
        assert len(sim.path) >= 2
        for _ in range(1500):
            sim.update(1.0 / 30.0)
            assert not sim.campus.collides_building(sim.x, sim.y, radius=0.5)
            if sim.state == "REACHED":
                break
        assert sim.state == "REACHED"

    # Clicking inside a building footprint must be rejected
    assert sim.navigate_to_point(-36.0, 95.0) is False
    assert sim.state == "BLOCKED"


def test_campus_web_api_and_websocket():
    with TestClient(app) as client:
        assert client.get("/campus").status_code == 200
        st = client.get("/api/campus/state")
        assert st.status_code == 200
        assert st.json()["robot"]["x"] == 0.0

        res = client.post("/api/campus/action", json={"action": "waypoint", "value": "central_library"})
        assert res.status_code == 200
        assert res.json()["state"]["robot"]["state"] == "NAVIGATING"
        assert res.json()["state"]["robot"]["dest_id"] == "central_library"

        with client.websocket_connect("/ws/campus") as ws:
            msg = ws.receive_json()
            assert "roads" in msg
            assert "buildings" in msg
