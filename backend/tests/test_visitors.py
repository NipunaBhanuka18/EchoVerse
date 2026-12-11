"""Visitor onboarding: POST /api/v1/residents/spawn and the custom-resident cap."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine.economy import TICKS_PER_HOUR
from app.engine.residents import MAX_VISITORS, VISITOR_GREED, VISITOR_WALLET
from app.engine.simulation import sanitize_visitor_name
from app.main import create_app
from app.schemas.world import AgentRole, ResourceType, ZoneName
from tests.conftest import make_engine, run
from tests.test_deterministic_replay import components
from tests.test_invariants import money

H = TICKS_PER_HOUR
FOUNDERS = {f"a{i:02d}" for i in range(1, 17)}


def client() -> TestClient:
    return TestClient(create_app(Settings(_env_file=None), autostart=False))  # type: ignore[call-arg]


def test_spawn_endpoint_creates_a_resident_in_the_residential_zone():
    with client() as c:
        r = c.post("/api/v1/residents/spawn", json={"name": "  Ada   Lovelace  ", "role": "miner"})
        engine = c.app.state.sessions.peek()  # type: ignore[attr-defined]
        assert r.status_code == 200
        ack = r.json()
        a = ack["agent"]
        assert ack["accepted"] and ack["recycled_id"] is None
        assert ack["visitors"] == 1 and ack["max_visitors"] == MAX_VISITORS
        assert a["id"] == "v01" and a["name"] == "Ada Lovelace" and a["role"] == "miner"
        assert a["wallet"] == VISITOR_WALLET and a["inventory"] == {"bread": 1, "ore": 0}
        assert a["personality"]["greed"] == VISITOR_GREED
        assert engine.grid.zone_at(tuple(a["home"])) is ZoneName.RESIDENTIAL
        assert engine.grid.zone_at(tuple(a["work"])) is ZoneName.MINE
        assert (a["x"], a["y"]) == (float(a["home"][0]), float(a["home"][1]))
        assert all(0 <= v <= 1 for v in a["bdi"]["desires"].values())
        assert sum(a["bdi"]["desires"].values()) > 0  # appraised, not left at zero
        # Every client sees the newcomer, and the town paper welcomes them.
        world = c.get("/api/v1/world").json()
        assert len(world["agents"]) == 17
        assert any("Ada Lovelace" in p["content"] for p in world["posts"])
        assert c.get("/api/v1/agents/v01").json()["name"] == "Ada Lovelace"
        # The newcomer is a full resident: the X-Ray and BDI trace work for them too.
        assert c.get("/api/v1/agents/v01/trace").status_code == 200


def test_spawn_validation_and_name_fallback():
    with client() as c:
        assert c.post("/api/v1/residents/spawn", json={"name": "Bo", "role": "mayor"}).status_code == 422
        assert c.post("/api/v1/residents/spawn", json={"name": "Bo"}).status_code == 422
        assert c.post("/api/v1/residents/spawn", json={"role": "guard", "wallet": 9999}).status_code == 422
        assert c.post("/api/v1/residents/spawn", json={"name": "x" * 65, "role": "guard"}).status_code == 422
        blank = c.post("/api/v1/residents/spawn", json={"name": "   ", "role": "guard"}).json()["agent"]
        assert blank["name"] and len(blank["name"]) <= 20  # a town name, never empty
        dup = c.post("/api/v1/residents/spawn", json={"name": "Mara Fenwick", "role": "farmer"}).json()["agent"]
        assert dup["name"] == "Mara Fenwick 2"  # founders keep their names unambiguous


@pytest.mark.parametrize(("raw", "clean"), [
    ("Ada", "Ada"),
    ("  José   María  ", "José María"),
    ("<script>alert(1)</script>", "script alert 1 scrip"),
    ("O'Brien-Smith", "O'Brien-Smith"),
    ("a_very_long_name_that_goes_on", "a very long name tha"),
    ("\n\t !!! ", ""),
    ("--- ...", ""),
])
def test_names_are_sanitized_to_twenty_safe_characters(raw, clean):
    assert sanitize_visitor_name(raw) == clean
    assert len(sanitize_visitor_name(raw)) <= 20


def test_cap_recycles_the_oldest_visitor_and_never_a_founder(clock):
    e = make_engine(clock)
    spawned, recycled = [], []
    for i in range(MAX_VISITORS + 3):
        agent, gone = e.spawn_visitor(f"Guest {i}", list(AgentRole)[i % len(AgentRole)])
        spawned.append(agent.id)
        recycled.append(gone)
        run(e, clock, 20)
        assert len(e.visitor_ids()) == min(i + 1, MAX_VISITORS)
        assert FOUNDERS <= set(e.agents)
    assert recycled == [None] * MAX_VISITORS + spawned[:3]  # oldest first
    assert e.visitor_ids() == spawned[3:]
    assert len(set(spawned)) == len(spawned)  # ids are never reused
    assert len(e.agents) == 16 + MAX_VISITORS
    with pytest.raises(ValueError):
        e._retire_visitor("a01")


def test_spawning_and_recycling_conserve_money_and_leave_no_dangling_references(clock):
    e = make_engine(clock, seed=7)
    m0 = money(e)
    roles = [AgentRole.MERCHANT, AgentRole.FARMER, AgentRole.MERCHANT, AgentRole.JOURNALIST, AgentRole.GUARD]
    for day_hour in range(2 * 24):
        if day_hour % 5 == 0:  # ten spawns over two days: the cap recycles six of them
            e.spawn_visitor("", roles[day_hour // 5 % len(roles)])
            assert money(e) == pytest.approx(m0, abs=1e-6)
        run(e, clock, H)
        gone = {f"v{i:02d}" for i in range(1, e._visitor_seq + 1)} - set(e.agents)
        for a in e.agents.values():
            assert a.wallet >= 0
            assert not gone & set(a.bdi.beliefs.trust_scores)
            assert not gone & set(a.bdi.beliefs.known_hoarders)
            assert set(e.rt[a.id].hoarder_seen) <= set(a.bdi.beliefs.known_hoarders)
        assert not any(gone & set(k) for k in e.trade_memory)
    assert e._visitor_seq == 10 and len(e.visitor_ids()) == MAX_VISITORS
    assert money(e) == pytest.approx(m0, abs=1e-6)


def test_visitors_trade_and_live_like_residents(clock):
    e = make_engine(clock, seed=3)
    agent, _ = e.spawn_visitor("Trader Tess", AgentRole.MERCHANT)
    run(e, clock, 24 * H)
    assert agent.bdi.intention is not None and e.rt[agent.id].decisions  # deliberates like anyone else
    assert agent.wallet != VISITOR_WALLET  # worked a market shift (commission) and bought bread
    assert e.economy.money_factor == pytest.approx(
        (sum(a.wallet for a in e.agents.values()) / (e._reference_wallets + VISITOR_WALLET)) ** 0.5, rel=1e-6)


def test_spawn_consumes_no_world_rng_and_keeps_replay_bit_for_bit(clock):
    e = make_engine(clock, seed=11)
    run(e, clock, 2 * H)
    rng, trade_rng = e.rng.getstate(), e.trade_rng.getstate()
    e.spawn_visitor("Quiet Quill", AgentRole.JOURNALIST)
    e.spawn_visitor("Ore Otto", AgentRole.MINER)
    assert e.rng.getstate() == rng and e.trade_rng.getstate() == trade_rng
    run(e, clock, 2 * H)  # checkpoint at hour 4 includes the visitors
    run(e, clock, 2 * H)
    original = components(e)
    assert e.restore(4 * H) is not None
    run(e, clock, 2 * H)
    assert components(e) == original


# ── v1.1: visitor nudges ──────────────────────────────────────────────────────
def test_market_nudge_sends_the_resident_to_trade_even_with_bread_in_pocket(clock):
    from app.schemas.world import Activity

    from app.brain.gatekeeper import CognitiveGatekeeper
    from app.engine.metrics import Ablation
    from app.engine.simulation import WorldEngine

    # Cognition off: an encounter's reply on the same tick would claim the reconsideration.
    e = WorldEngine(CognitiveGatekeeper(Settings(brain_mode="mock", _env_file=None), clock=clock),  # type: ignore[call-arg]
                    seed=5, warmup_ticks=0, ablation=Ablation(cognition=False))
    v, _ = e.spawn_visitor("Nudge Nell", AgentRole.MINER)
    run(e, clock, 1)  # first deliberation: committed to an ordinary plan
    assert v.bdi.intention is not None and v.bdi.intention.goal.value != "eat"
    assert v.inventory[ResourceType.BREAD] == 1  # would normally just eat from pocket
    ack = e.nudge(v.id, "market")
    assert ack.applied and "Market" in ack.message
    bought = None
    for _ in range(2 * H):
        run(e, clock, 1)
        bought = next((t for t in e.trades if t.buyer_id == v.id), None)
        if bought:
            break
    assert bought is not None, "nudged resident never reached the stalls"
    assert e.rt[v.id].nudge_until == 0  # one visit fulfils the nudge
    assert e.stats.reconsider_reasons["visitor_nudge"] >= 1
    assert e.stats.reconsider_reasons["cognition_nudge"] == 0  # not counted as cognition
    # Never during the sleep window.
    run(e, clock, (23 - 6) * H - e.tick)
    assert not e.nudge("a01", "market").applied
    assert e.agents["a01"].activity in (Activity.SLEEPING, Activity.WALKING, Activity.IDLE)


def test_rumor_nudge_whispers_to_the_nearest_resident_through_the_cascade(clock):
    from app.engine.simulation import TOWN_GOSSIP

    e = make_engine(clock, seed=9)
    run(e, clock, 2 * H)
    v, _ = e.spawn_visitor("Whisper Wynn", AgentRole.GUARD)
    near = e.agents["a12"]
    v.x, v.y = near.x + 0.5, near.y  # stand right next to Captain Thorn
    trust_before = {a.id: dict(a.bdi.beliefs.trust_scores) for a in e.agents.values()}
    heard = set()
    for _ in range(len(TOWN_GOSSIP)):
        ack = e.nudge(v.id, "rumor")
        assert ack.applied and ack.target_id is not None
        listener = e.agents[ack.target_id]
        rid = listener.bdi.beliefs.active_rumors[-1]
        r = e.rumors[rid]
        assert r.text in TOWN_GOSSIP and r.subject_id is None and not r.negative
        assert r.hops[-1].source == v.id and r.hops[-1].target == listener.id
        heard.add(rid)
    assert len(heard) == len(TOWN_GOSSIP)  # a new item each time…
    assert not e.nudge(v.id, "rumor").applied  # …until the listener has heard them all
    assert len(e.rumors) == len(TOWN_GOSSIP)  # bounded: no unbounded rumor growth from clicks
    # Harmless gossip names nobody, so nobody's trust moved.
    assert {a.id: dict(a.bdi.beliefs.trust_scores) for a in e.agents.values()} == trust_before
    for other in e.agents.values():
        if other.id != v.id:
            other.activity = other.activity.SLEEPING
    assert "Nobody" in e.nudge(v.id, "rumor").message


def test_stimulus_nudge_is_clamped_to_the_treasury_and_conserves_money(clock):
    e = make_engine(clock, seed=4)
    v, _ = e.spawn_visitor("Lucky Lou", AgentRole.FARMER)
    m0 = money(e)
    t0, w0 = e.economy.treasury, v.wallet
    ack = e.nudge(v.id, "stimulus")
    assert ack.applied and ack.amount == 50.0
    assert v.wallet == w0 + 50.0 and e.economy.treasury == t0 - 50.0
    assert money(e) == pytest.approx(m0, abs=1e-9)
    e.economy.treasury = 20.0  # a nearly empty treasury pays only what it holds
    m1 = money(e)
    ack = e.nudge(v.id, "stimulus")
    assert ack.applied and ack.amount == 20.0 and e.economy.treasury == 0.0
    assert money(e) == pytest.approx(m1, abs=1e-9)
    ack = e.nudge(v.id, "stimulus")
    assert not ack.applied and ack.amount == 0.0 and e.economy.treasury == 0.0
    e.economy.treasury = -5.0  # a deficit treasury pays nothing and stays where it was
    assert not e.nudge(v.id, "stimulus").applied and e.economy.treasury == -5.0


def test_nudges_over_a_day_conserve_money(clock):
    e = make_engine(clock, seed=13)
    m0 = money(e)
    v, _ = e.spawn_visitor("Busy Bee", AgentRole.MERCHANT)
    for h in range(24):
        for action in ("market", "rumor", "stimulus"):
            if e.nudge_cooldown(v.id, action) == 0:  # type: ignore[arg-type]
                e.nudge(v.id, action)  # type: ignore[arg-type]
                e.nudge("a0" + str(1 + h % 9), action)  # type: ignore[arg-type]
        run(e, clock, H)
        assert money(e) == pytest.approx(m0, abs=1e-6)


def test_market_nudge_never_beats_sleep_and_needs_coins(clock):
    from app.engine import bdi

    e = make_engine(clock)
    a = e.agents["a05"]
    base = bdi.Context(tick=0, sleep_window=False, on_shift=True, leisure=False, has_bread=True,
                       can_shop=True, bread_price=1.0, bread_base_price=1.0)
    nudged = bdi.Context(**{**{f: getattr(base, f) for f in base.__slots__}, "nudge_market": True})
    u0, u1 = bdi.option_utilities(a, a.bdi.desires, base), bdi.option_utilities(a, a.bdi.desires, nudged)
    assert u1[bdi.G.EAT] == pytest.approx(u0[bdi.G.EAT] + bdi.NUDGE_BONUS)
    assert bdi.deliberate(a, a.bdi.desires, nudged).plan == ["walk_market", "trade", "eat"]
    for blocked in ({"sleep_window": True}, {"can_shop": False}):
        ctx = bdi.Context(**{**{f: getattr(nudged, f) for f in nudged.__slots__}, **blocked})
        plain = bdi.Context(**{**{f: getattr(ctx, f) for f in ctx.__slots__}, "nudge_market": False})
        assert bdi.option_utilities(a, a.bdi.desires, ctx) == bdi.option_utilities(a, a.bdi.desires, plain)


def test_nudge_endpoint_contract():
    with client() as c:
        v = c.post("/api/v1/residents/spawn", json={"name": "Api Ada", "role": "farmer"}).json()["agent"]
        assert c.post("/api/v1/residents/zzz/nudge", json={"action": "market"}).status_code == 404
        assert c.post(f"/api/v1/residents/{v['id']}/nudge", json={"action": "teleport"}).status_code == 422
        assert c.post(f"/api/v1/residents/{v['id']}/nudge", json={"action": "stimulus", "amount": 9e9}).status_code == 422
        r = c.post(f"/api/v1/residents/{v['id']}/nudge", json={"action": "stimulus"})
        assert r.status_code == 200 and r.json()["applied"] and r.json()["amount"] == 50.0
        assert r.json()["wallet"] == pytest.approx(v["wallet"] + 50.0)
        # One stimulus per resident per half game-hour, so clicks can't drain the treasury.
        assert c.post(f"/api/v1/residents/{v['id']}/nudge", json={"action": "stimulus"}).status_code == 429
        assert c.post("/api/v1/residents/a01/nudge", json={"action": "stimulus"}).status_code == 200


def test_spawned_resident_has_an_intention_immediately(clock):
    e = make_engine(clock, seed=21)
    v, _ = e.spawn_visitor("Day One", AgentRole.FARMER)  # 06:00: wake window, before shift
    assert v.bdi.intention is not None and v.bdi.intention.status == "active"
    assert e.rt[v.id].last_reason == "no_intention" and e.rt[v.id].decisions
    run(e, clock, (23 - 6) * H)  # night: a newcomer heads to bed, not "Deciding what to do…"
    night, _ = e.spawn_visitor("Night Owl", AgentRole.MINER)
    assert night.bdi.intention is not None and night.bdi.intention.goal.value == "sleep"


def test_market_nudge_updates_the_intention_immediately_and_reports_sleep(clock):
    e = make_engine(clock, seed=22)
    v, _ = e.spawn_visitor("Quick Quinn", AgentRole.GUARD)
    assert v.bdi.intention is not None and v.bdi.intention.goal.value != "eat"
    ack = e.nudge(v.id, "market")
    assert ack.applied
    # No tick in between: the intention already changed, and the ack carries it to the UI.
    assert v.bdi.intention.goal.value == "eat" and v.bdi.intention.plan == ["walk_market", "trade", "eat"]
    assert ack.agent.bdi.intention is not None and ack.agent.bdi.intention.goal.value == "eat"
    assert e.rt[v.id].last_reason == "visitor_nudge"
    run(e, clock, (23 - 6) * H - e.tick)
    ack = e.nudge(v.id, "market")
    assert not ack.applied and ack.message == "Quick is asleep until morning."
