from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def client() -> TestClient:
    return TestClient(create_app(Settings(_env_file=None), autostart=False))  # type: ignore[call-arg]


def test_health_map_world():
    with client() as c:
        assert c.get("/health").json()["status"] == "ok"
        m = c.get("/api/v1/map").json()
        assert m["width"] == 24 and m["height"] == 16 and len(m["tiles"]) == 16
        w = c.get("/api/v1/world").json()
        assert len(w["agents"]) == 16 and w["cognition"]["effective_mode"] == "mock"
        assert c.get("/api/v1/agents/a01").json()["name"] == "Mara Fenwick"
        assert c.get("/api/v1/agents/zzz").status_code == 404


def test_god_mode_validation_and_effects():
    with client() as c:
        assert c.post("/api/v1/god-mode", json={"type": "METEOR"}).status_code == 422
        assert c.post("/api/v1/god-mode", json={"type": "CUSTOM_RUMOR"}).status_code == 422
        assert c.post("/api/v1/god-mode", json={"type": "DROUGHT", "x": 1}).status_code == 422
        r = c.post("/api/v1/god-mode", json={"type": "DROUGHT"})
        assert r.status_code == 200 and r.json()["shock"]["type"] == "DROUGHT"
        r = c.post("/api/v1/god-mode",
                   json={"type": "CUSTOM_RUMOR", "message": "The mayor hoards bread", "target_agent_id": "a09"})
        assert r.status_code == 200
        assert c.get("/api/v1/agents/a09").json()["bdi"]["beliefs"]["active_rumors"] == ["r1"]


def test_control():
    with client() as c:
        assert c.post("/api/v1/control", json={"action": "pause"}).json()["paused"] is True
        assert c.post("/api/v1/control", json={"action": "speed", "speed": 4}).json()["speed"] == 4
        assert c.post("/api/v1/control", json={"action": "speed"}).status_code == 422
        assert c.post("/api/v1/control", json={"action": "speed", "speed": 50}).status_code == 422
        assert c.post("/api/v1/control", json={"action": "reset"}).json()["tick"] == 0
