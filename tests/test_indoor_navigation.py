"""Comprehensive tests for the Indoor Navigation Module (all 7 required scenarios + API)."""

from fastapi.testclient import TestClient

from backend.indoor_navigator import IndoorNavigator
from backend.web_server import app


def _step_until_done(nav: IndoorNavigator, max_steps: int = 1200) -> None:
    for _ in range(max_steps):
        nav.update(1.0 / 30.0)
        # Verify marker NEVER enters a wall or blocked cell
        assert nav.bmap.is_walkable(
            nav.marker_floor,
            int(nav.marker_x),
            int(nav.marker_y),
        )
        if nav.state in ("REACHED", "UNREACHABLE", "STOPPED"):
            break


def test_1_college_entrance_to_library():
    nav = IndoorNavigator("college")
    assert nav.set_start("main_entrance")
    assert nav.set_destination("library")
    assert nav.start_navigation() is True
    _step_until_done(nav)
    assert nav.state == "REACHED"
    assert nav.progress_percent == 100.0


def test_2_hospital_reception_to_room():
    nav = IndoorNavigator("hospital")
    assert nav.set_start("reception")
    assert nav.set_destination("general_room")
    assert nav.start_navigation() is True
    _step_until_done(nav)
    assert nav.state == "REACHED"

    # Also verify multi-floor route: Reception (F1) -> ICU (F2)
    assert nav.set_start("reception")
    assert nav.set_destination("icu")
    assert nav.start_navigation() is True
    _step_until_done(nav, max_steps=1800)
    assert nav.state == "REACHED"
    assert nav.marker_floor == 2


def test_3_mall_entrance_to_selected_shop():
    nav = IndoorNavigator("mall")
    assert nav.set_start("mall_entrance")
    assert nav.set_destination("tech_hub")
    assert nav.start_navigation() is True
    _step_until_done(nav)
    assert nav.state == "REACHED"


def test_4_block_corridor_triggers_automatic_alternative_routing():
    nav = IndoorNavigator("college")
    nav.set_start("main_entrance")
    nav.set_destination("library")
    original_nodes = list(nav.path_result.nodes)
    assert len(original_nodes) > 4

    # Block a corridor cell on the original route
    mid_node = original_nodes[len(original_nodes) // 2]
    assert nav.toggle_obstacle(*mid_node, obs_type="corridor_block") is True
    assert nav.path_result.found is True
    assert mid_node not in nav.path_result.nodes

    assert nav.start_navigation() is True
    _step_until_done(nav)
    assert nav.state == "REACHED"


def test_5_unreachable_destination_displays_clear_error():
    nav = IndoorNavigator("college")
    nav.set_start("main_entrance")
    nav.set_destination("library")
    # Library door is at (1, 3, 4) -> block the door cell itself
    lib_door = nav.bmap.rooms_by_id["library"].door_node
    assert nav.toggle_obstacle(*lib_door, obs_type="closed_room") is True
    assert nav.start_navigation() is False
    assert nav.state == "UNREACHABLE"
    assert nav.error_message != ""


def test_6_pause_resume_and_stop_navigation():
    nav = IndoorNavigator("college")
    nav.set_start("main_entrance")
    nav.set_destination("cs_dept")
    assert nav.start_navigation() is True
    assert nav.state == "NAVIGATING"

    for _ in range(15):
        nav.update(1.0 / 30.0)
    pos_before_pause = (nav.marker_x, nav.marker_y)

    nav.pause()
    assert nav.state == "PAUSED"
    for _ in range(15):
        nav.update(1.0 / 30.0)
    assert (nav.marker_x, nav.marker_y) == pos_before_pause

    nav.resume()
    assert nav.state == "NAVIGATING"
    nav.update(1.0 / 30.0)

    nav.stop()
    assert nav.state == "STOPPED"


def test_7_kannada_and_english_voice_commands_and_wall_safety():
    nav = IndoorNavigator("college")
    res_kn = nav.execute_voice_command("ಲೈಬ್ರರಿಗೆ ಹೋಗು")
    assert res_kn["matched"] is True
    assert nav.dest_id == "library"
    assert nav.state == "NAVIGATING"

    res_en = nav.execute_voice_command("Stop")
    assert res_en["matched"] is True
    assert nav.state == "STOPPED"

    # Manual forward/turn must never cross a wall
    for _ in range(10):
        nav.step_manual_move("FORWARD")
        assert nav.bmap.is_walkable(nav.marker_floor, int(nav.marker_x), int(nav.marker_y))


def test_indoor_web_api_endpoints():
    with TestClient(app) as client:
        assert client.get("/indoor").status_code == 200
        state_res = client.get("/api/indoor/state")
        assert state_res.status_code == 200
        assert state_res.json()["building"]["id"] == "college"

        act_res = client.post(
            "/api/indoor/action",
            json={"action": "building", "value": "mall"},
        )
        assert act_res.status_code == 200
        assert act_res.json()["state"]["building"]["id"] == "mall"

        with client.websocket_connect("/ws/indoor") as ws:
            msg = ws.receive_json()
            assert "navigation" in msg
            assert "floors" in msg


def test_8_critical_stop_priority_and_resume_from_saved_position():
    nav = IndoorNavigator("college")
    nav.set_start("main_entrance")
    nav.set_destination("library")
    assert nav.start_navigation() is True

    # Advance partially along route
    for _ in range(20):
        nav.update(1.0 / 30.0)
    saved_pos = (nav.marker_x, nav.marker_y, nav.path_index)

    # Compound phrase containing STOP must still prioritize STOP immediately
    res_stop = nav.execute_voice_command("ಮುಂದೆ ಹೋಗು ನಿಲ್ಲು")
    assert res_stop["action"] == "STOP"
    assert res_stop["priority"] == "CRITICAL"
    assert nav.state == "STOPPED"

    # Position must remain preserved while stopped
    for _ in range(10):
        nav.update(1.0 / 30.0)
    assert (nav.marker_x, nav.marker_y, nav.path_index) == saved_pos

    # Resume in Kannada continues from saved position
    res_resume = nav.execute_voice_command("ಮತ್ತೆ ಪ್ರಾರಂಭಿಸು")
    assert res_resume["action"] == "RESUME"
    assert nav.state == "NAVIGATING"

    # English Halt/Pause also trigger immediate STOP
    nav.execute_voice_command("Pause")
    assert nav.state == "STOPPED"
    nav.execute_voice_command("Resume")
    assert nav.state == "NAVIGATING"
    nav.execute_voice_command("ಹಾಲ್ಟ್")
    assert nav.state == "STOPPED"


def test_9_lab_voice_commands_and_3d_endpoint():
    nav = IndoorNavigator("college")
    nav.set_language("en")
    assert nav.language == "en"

    res_lab = nav.execute_voice_command("ಲ್ಯಾಬ್‌ಗೆ ಹೋಗು")
    assert res_lab["matched"] is True
    assert nav.state == "NAVIGATING"

    nav.execute_voice_command("Stop")
    assert nav.state == "STOPPED"

    res_lab_en = nav.execute_voice_command("Go to laboratory")
    assert res_lab_en["matched"] is True
    assert nav.state == "NAVIGATING"

    with TestClient(app) as client:
        assert client.get("/indoor3d").status_code == 200
        lang_res = client.post("/api/indoor/action", json={"action": "language", "value": "en"})
        assert lang_res.status_code == 200
        assert lang_res.json()["state"]["navigation"]["language"] == "en"
