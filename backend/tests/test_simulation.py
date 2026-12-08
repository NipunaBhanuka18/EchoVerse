from collections import Counter

from app.engine.economy import BREAD
from app.engine.simulation import in_window
from app.schemas.world import AgentRole, GodModeEvent, ShockType
from tests.conftest import FakeClock, make_engine, run


def test_sixteen_residents_five_roles():
    e = make_engine(FakeClock())
    assert len(e.agents) == 16
    roles = Counter(a.role for a in e.agents.values())
    assert set(roles) == set(AgentRole)
    assert len({a.home for a in e.agents.values()}) == 16


def test_in_window_wraps_midnight():
    assert in_window(23, 22, 6) and in_window(3, 22, 6) and not in_window(12, 22, 6)
    assert in_window(9, 8, 17) and not in_window(17, 8, 17)


def test_same_seed_same_world():
    c1, c2 = FakeClock(), FakeClock()
    e1, e2 = make_engine(c1), make_engine(c2)
    run(e1, c1, 900)
    run(e2, c2, 900)
    s1, s2 = e1.snapshot(), e2.snapshot()
    assert s1.agents == s2.agents
    assert s1.market == s2.market
    assert [p.content for p in s1.posts] == [p.content for p in s2.posts]


def test_agents_commute_work_and_get_paid():
    c = FakeClock()
    e = make_engine(c)
    wallets0 = {a.id: a.wallet for a in e.agents.values()}
    run(e, c, 5 * 60)  # 06:00 → 11:00
    farmers = [a for a in e.agents.values() if a.role is AgentRole.FARMER]
    assert sum(a.activity.value == "working" for a in farmers) >= 2
    assert any(a.wallet > wallets0[a.id] for a in farmers)
    for a in e.agents.values():
        assert e.grid.in_bounds((round(a.x), round(a.y)))


def test_encounters_produce_dialogue_and_memories():
    c = FakeClock()
    e = make_engine(c)
    run(e, c, 24 * 60)
    m = e.gatekeeper.meter()
    assert m.mock_decisions_count > 10 and m.llm_calls_count == 0
    assert any(a.memories for a in e.agents.values())
    assert any(a.bdi.beliefs.trust_scores for a in e.agents.values())


def test_drought_inflates_bread():
    c1, c2 = FakeClock(), FakeClock()
    calm, dry = make_engine(c1), make_engine(c2)
    dry.apply_god_mode(GodModeEvent(type=ShockType.DROUGHT))
    run(calm, c1, 36 * 60)
    run(dry, c2, 36 * 60)
    assert dry.economy.prices[BREAD] > 1.3 * calm.economy.prices[BREAD]
    assert any(p.kind == "system" for p in dry.posts)


def test_stimulus_injects_money_and_tax_hike_sets_rate():
    c = FakeClock()
    e = make_engine(c)
    before = sum(a.wallet for a in e.agents.values())
    e.apply_god_mode(GodModeEvent(type=ShockType.STIMULUS, magnitude=50))
    assert sum(a.wallet for a in e.agents.values()) == before + 50 * 16
    e.apply_god_mode(GodModeEvent(type=ShockType.TAX_HIKE, magnitude=30))
    run(e, c, 1)
    assert e.economy.tax_rate == 0.30


def test_rumor_propagates_through_encounters():
    c = FakeClock()
    e = make_engine(c)
    e.apply_god_mode(GodModeEvent(type=ShockType.CUSTOM_RUMOR, message="The well is poisoned",
                                  target_agent_id="a04"))
    assert e.rumors["r1"].reach == 1
    run(e, c, 24 * 60)
    assert e.rumors["r1"].reach > 2
    assert sum("r1" in a.bdi.beliefs.active_rumors for a in e.agents.values()) == e.rumors["r1"].reach


def test_shocks_expire():
    c = FakeClock()
    e = make_engine(c)
    e.apply_god_mode(GodModeEvent(type=ShockType.GOLD_RUSH))
    assert e.economy.wage_mult[AgentRole.MINER] == 2.0
    run(e, c, 2 * 24 * 60 + 1)
    assert not e.shocks and e.economy.wage_mult[AgentRole.MINER] == 1.0


def test_delta_drains_new_posts():
    c = FakeClock()
    e = make_engine(c)
    e.apply_god_mode(GodModeEvent(type=ShockType.STIMULUS))
    assert e.delta().new_posts
    assert e.delta().new_posts == []


# ── Phase 2: BDI, bargaining, warm-up ────────────────────────────────────────
def test_warmup_starts_day1_at_steady_state_without_cognition():
    c = FakeClock()
    e = make_engine(c, warmup=True)
    assert e.tick == 0 and (e.clock.day, e.clock.hour) == (1, 6)
    assert not e.posts and not e.trades and not e.conversations and len(e.history) == 1
    assert all(not a.memories and not a.bdi.beliefs.trust_scores for a in e.agents.values())
    assert e.gatekeeper.meter().mock_decisions_count == 0  # silent pre-roll: no cognition at all
    assert e.economy.gdp_24h > 0  # GDP window already populated
    run(e, c, 24 * 60)
    day1 = [p.bread_price for p in e.history if p.day == 1]
    base = e.economy.base_prices[BREAD]
    assert min(day1) > 0.6 * base, "no first-evening price crash"


def test_every_agent_has_a_bdi_stack_and_intentions():
    c = FakeClock()
    e = make_engine(c)
    run(e, c, 3 * 60)
    for a in e.agents.values():
        d = a.bdi.desires
        assert 0 <= d.survival <= 1 and 0 <= d.wealth <= 1 and 0 <= d.reputation <= 1
        assert a.bdi.intention is not None and a.bdi.intention.reason
    goals = {a.bdi.intention.goal.value for a in e.agents.values() if a.bdi.intention}
    assert "work" in goals


def test_market_bargaining_produces_game_outcomes_and_trust():
    c = FakeClock()
    e = make_engine(c, warmup=True)
    run(e, c, 3 * 24 * 60)
    outcomes = Counter(t.outcome.value for t in e.trades)
    assert outcomes["fair"] > 0
    assert outcomes["seller_defected"] + outcomes["buyer_defected"] > 0
    for t in e.trades:
        if t.outcome.value in ("seller_defected", "buyer_defected"):
            assert t.surplus > 0
        if t.outcome.value == "deadlock":
            assert t.qty == 0 and t.paid == 0


def test_betrayal_marks_hoarder_and_triggers_accusation():
    c = FakeClock()
    e = make_engine(c, warmup=True)
    run(e, c, 3 * 24 * 60)
    betrayals = [cv for cv in e.conversations if cv.kind == "betrayal"]
    assert betrayals, "expected at least one betrayal accusation in 3 days"
    assert all(cv.trust_delta < 0 for cv in betrayals)
    assert any(a.bdi.beliefs.known_hoarders for a in e.agents.values())


def test_delta_carries_effects_trades_and_conversations():
    c = FakeClock()
    e = make_engine(c, warmup=True)
    kinds: set[str] = set()
    trades = convos = 0
    for _ in range(12 * 60):
        c.t += 0.15
        e.step()
        d = e.delta()
        kinds |= {fx.kind for fx in d.effects}
        trades += len(d.new_trades)
        convos += len(d.new_conversations)
        assert all(f.intention is not None or f.activity.value in ("idle", "walking") for f in d.agents)
    assert {"coins", "hunger", "spend"} <= kinds
    assert trades > 0 and convos > 0
