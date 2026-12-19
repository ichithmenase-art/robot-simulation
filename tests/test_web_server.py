"""Tests for the FastAPI web backend and WebSocket state stream."""

from fastapi.testclient import TestClient

from backend.web_server import app


def test_web_dashboard_rest_and_websocket():
    with TestClient(app) as client:
        # 1. Serve HTML dashboard
        res_html = client.get("/")
        assert res_html.status_code == 200
        assert "ROBO-KANNADALLI" in res_html.text

        # 2. Initial state
        res_state = client.get("/api/state")
        assert res_state.status_code == 200
        data = res_state.json()
        assert data["map"]["env_key"] == "hospital"
        assert data["robot"]["state"] == "IDLE"

        # 3. Kannada voice text command -> navigate to reception
        res_cmd = client.post(
            "/api/command",
            json={"source": "VOICE", "cmd_type": "VOICE_TEXT", "cmd_val": "ಸ್ವಾಗತ ಕೌಂಟರ್"},
        )
        assert res_cmd.status_code == 200
        cmd_state = res_cmd.json()["state"]
        assert cmd_state["robot"]["active_mode"] == "AUTO"
        assert cmd_state["robot"]["destination_name_en"] == "Reception Counter"

        # 4. Switch environment to college
        res_env = client.post(
            "/api/command",
            json={"source": "WEB", "cmd_type": "ENV", "cmd_val": "college"},
        )
        assert res_env.status_code == 200
        assert res_env.json()["state"]["map"]["env_key"] == "college"

        # 5. Database logs endpoint
        res_db = client.get("/api/db/logs")
        assert res_db.status_code == 200
        assert "commands" in res_db.json()

        # 6. WebSocket streams live state
        with client.websocket_connect("/ws") as ws:
            ws_msg = ws.receive_json()
            assert "robot" in ws_msg
            assert "map" in ws_msg
