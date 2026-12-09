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


def test_phase3_endpoints():
    with client() as c:
        h = c.get("/api/v1/history").json()
        assert h["capacity"] == 240 and [f["tick"] for f in h["frames"]] == [0]
        assert c.get("/api/v1/history/0").json()["clock"]["tick"] == 0
        assert c.get("/api/v1/history/7").status_code == 404
        assert c.post("/api/v1/replay/7").status_code == 404
        ack = c.post("/api/v1/replay/0").json()
        assert ack["accepted"] and ack["clock"]["tick"] == 0 and ack["discarded_frames"] == 0
        assert c.get("/api/v1/history").json()["markers"][-1]["kind"] == "fork"

        net = c.get("/api/v1/network").json()
        assert len(net["nodes"]) == 16 and 0 <= net["polarization"] <= 1
        assert c.get("/api/v1/network?tick=0").json()["tick"] == 0
        assert c.get("/api/v1/network?tick=5").status_code == 404

        tel = c.get("/api/v1/telemetry").json()
        assert tel["calls"] == [] and tel["meter"]["model_fast"] == "gemini-3.5-flash-lite"
        assert c.get("/api/v1/world").json()["boycotts"] == []


def test_polish_endpoints():
    with client() as c:
        x = c.get("/api/v1/agents/a01/xray").json()
        assert x["agent_id"] == "a01" and "utilities" in x
        assert c.get("/api/v1/agents/zzz/xray").status_code == 404
        sv = c.get("/api/v1/telemetry").json()["savings"]
        assert sv["agents"] == 16 and sv["cost_saved_pct"] == 100.0
        ack = c.post("/api/v1/scenarios/bread_cartel").json()
        assert ack["focus_agent_id"] == "a09" and len(ack["steps"]) == 4
        assert c.post("/api/v1/scenarios/drought_fork").json()["fork_tick"] == 0
        assert c.post("/api/v1/scenarios/nope").status_code == 422
        rumor = c.get("/api/v1/world").json()["rumors"][-1]
        assert rumor["subject_id"] == "a09" and rumor["negative"] is True


def test_sandbox_endpoint():
    with client() as c:
        r = c.post("/api/v1/sandbox", json={"tax_rate": 0.2, "grant": {"agent_id": "a01", "amount": 25}})
        assert r.status_code == 200 and r.json()["tax_rate"] == 0.2 and len(r.json()["applied"]) == 2
        assert c.post("/api/v1/sandbox", json={}).status_code == 422
        assert c.post("/api/v1/sandbox", json={"tax_rate": 0.9}).status_code == 422
        assert c.post("/api/v1/sandbox", json={"grant": {"agent_id": "zzz", "amount": 5}}).status_code == 404
        assert "headlines" in c.get("/api/v1/world").json()


def test_trace_and_metrics_endpoints():
    with client() as c:
        t = c.get("/api/v1/agents/a01/trace").json()
        assert t["agent_id"] == "a01" and {"beliefs", "belief_error", "desires", "candidates",
                                           "intention", "reconsider_now", "recent_decisions"} <= t.keys()
        assert c.get("/api/v1/agents/zzz/trace").status_code == 404
        m = c.get("/api/v1/metrics").json()
        assert {"r_avoid", "fallback_rate", "intention_nudge_rate", "intention_completion_rate"} <= m.keys()
        assert c.get("/api/v1/world").json()["cognition"]["gated_by_inflight"] == 0
