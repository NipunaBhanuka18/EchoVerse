"""Per-visitor isolated worlds: isolation, pristine clones, LRU cap, idle expiry, shared LLM budget."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from app.brain.gatekeeper import CognitionLedger, CognitiveGatekeeper
from app.config import Settings
from app.main import create_app
from app.sessions import SessionManager
from tests.conftest import FakeClock, make_engine, run
from tests.test_brain import FakeGemini, situation
from tests.test_deterministic_replay import components


def mk_settings(**kw) -> Settings:
    return Settings(_env_file=None, **{"brain_mode": "mock", **kw})  # type: ignore[call-arg]


def client() -> TestClient:
    return TestClient(create_app(mk_settings(), autostart=False))


def test_sessions_are_isolated_over_http():
    with client() as c:
        a, b = {"X-Session-Id": "visitor-a"}, {"X-Session-Id": "visitor-b"}
        assert c.post("/api/v1/control", headers=a, json={"action": "speed", "speed": 4}).json()["speed"] == 4
        assert c.post("/api/v1/control", headers=a, json={"action": "pause"}).json()["paused"] is True
        c.post("/api/v1/residents/spawn", headers=a, json={"name": "Only In A", "role": "guard"})
        c.post("/api/v1/god-mode", headers=a, json={"type": "DROUGHT"})

        wa, wb = c.get("/api/v1/world", headers=a).json(), c.get("/api/v1/world", headers=b).json()
        assert (wa["speed"], wa["paused"], len(wa["agents"]), len(wa["active_shocks"])) == (4, True, 17, 1)
        assert (wb["speed"], wb["paused"], len(wb["agents"]), len(wb["active_shocks"])) == (1, False, 16, 0)
        # The query parameter (used by EventSource) addresses the same world as the header.
        assert c.get("/api/v1/world?session_id=visitor-a").json()["speed"] == 4
        # No id at all → the shared "default" world, also untouched.
        assert c.get("/api/v1/world").json()["speed"] == 1
        assert c.get("/health", headers=b).json()["sessions"] == 3
        assert c.get("/api/v1/world", headers={"X-Session-Id": "bad id!"}).status_code == 400
        assert c.get("/api/v1/world", headers={"X-Session-Id": "x" * 65}).status_code == 400


async def test_a_new_session_is_a_fresh_world_from_the_default_seed(clock):
    mgr = SessionManager(mk_settings(), autostart=False)
    await mgr.start()
    world = await mgr.get("fresh")
    reference = make_engine(clock, warmup=True)  # a production cold start, the slow way
    assert world.speed == 1.0 and not world.paused
    assert components(world) == components(reference)  # the clone is bit-identical
    # A reset restores the pristine copy (no 1.3 s warm-up), still bit-identical.
    run(world, FakeClock(), 300)
    world.speed = 4.0
    world.spawn_visitor("Temp", list(world.agents.values())[0].role)
    world.reset()
    assert components(world) == components(reference) and world.speed == 4.0  # reset keeps speed, as before
    # Each clone owns its state: mutating one never leaks into another or the template.
    other = await mgr.get("other")
    world.agents["a01"].wallet = 999.0
    assert other.agents["a01"].wallet != 999.0
    assert mgr._template is not None and mgr._template.agents["a01"].wallet != 999.0
    await mgr.aclose()


async def test_lru_cap_evicts_the_least_recently_active_unwatched_world():
    t = FakeClock()
    mgr = SessionManager(mk_settings(), autostart=False, max_sessions=3, clock=t)
    await mgr.start()
    w1 = await mgr.get("s1")
    q = w1.subscribe()  # s1 is being watched
    t.t += 1
    await mgr.get("s2")
    t.t += 1
    await mgr.get("s3")
    t.t += 1
    await mgr.get("s2")  # touch s2 → s3 is now the least recent unwatched world
    t.t += 1
    await mgr.get("s4")
    assert len(mgr) == 3 and "s3" not in mgr and all(k in mgr for k in ("s1", "s2", "s4"))
    assert mgr.evicted == 1
    # When every world is watched, the oldest still goes, and its viewers are told to reconnect.
    for sid in ("s2", "s4"):
        mgr.peek(sid).subscribe()  # type: ignore[union-attr]
    await mgr.get("s5")
    assert "s1" not in mgr and q.get_nowait() == ("close", "")
    await mgr.aclose()


async def test_idle_worlds_expire_but_watched_ones_stay():
    t = FakeClock()
    mgr = SessionManager(mk_settings(), autostart=False, idle_ttl_s=600, clock=t)
    await mgr.start()
    await mgr.get("idle")
    watched = await mgr.get("watched")
    watched.subscribe()
    t.t += 601
    await mgr.get("newcomer")  # lookups sweep expired worlds (as does the background sweeper)
    assert "idle" not in mgr and "watched" in mgr and mgr.expired == 1
    await mgr.aclose()


async def test_unwatched_session_worlds_do_not_tick():
    mgr = SessionManager(mk_settings(tick_interval_ms=20), autostart=True)
    await mgr.start()
    w = await mgr.get("quiet")
    await asyncio.sleep(0.15)
    assert w.tick == 0  # nobody watching: zero CPU
    q = w.subscribe()
    await asyncio.sleep(0.15)
    assert w.tick > 0 and not q.empty()
    await mgr.aclose()


async def test_llm_budget_and_meter_are_shared_across_sessions(clock):
    s = mk_settings(brain_mode="gemini", llm_call_budget=3, llm_max_inflight=10)
    ledger = CognitionLedger(s, gemini=FakeGemini())
    a = CognitiveGatekeeper(s, clock=clock, ledger=ledger)
    b = CognitiveGatekeeper(s, clock=clock, ledger=ledger)
    a.submit(situation())
    a.submit(situation())
    b.submit(situation())
    b.submit(situation())  # 4th call overall: over the process-wide budget → mock
    await asyncio.gather(*list(ledger.tasks))
    assert ledger.llm_calls == 3 and ledger.gated_budget == 1
    assert a.meter().llm_calls_count == b.meter().llm_calls_count == 3  # one meter for everyone
    assert a.own_calls == 2 and b.own_calls == 1
    assert len(a.telemetry().calls) == 2 and len(b.telemetry().calls) == 1  # each world sees its own log
    await a.aclose()
    assert ledger.gemini is not None  # closing a session world keeps the shared client
    await ledger.aclose()


async def test_inflight_cap_is_shared_across_sessions(clock):
    s = mk_settings(brain_mode="gemini", llm_call_budget=100, llm_max_inflight=2)
    ledger = CognitionLedger(s, gemini=FakeGemini())
    worlds = [CognitiveGatekeeper(s, clock=clock, ledger=ledger) for _ in range(3)]
    for gk in worlds:
        gk.submit(situation())
    assert len(ledger.tasks) == 2 and ledger.gated_inflight == 1
    await asyncio.gather(*list(ledger.tasks))
    await ledger.aclose()


@pytest.mark.parametrize("sid", ["", "a b", "ü", "x" * 65, "../etc"])
async def test_malformed_session_ids_are_rejected(sid):
    mgr = SessionManager(mk_settings(), autostart=False)
    with pytest.raises(ValueError):
        await mgr.get(sid)
