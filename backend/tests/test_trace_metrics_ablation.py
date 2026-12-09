"""Phase 4: explainable BDI traces, run metrics, and ablation switches."""

import pytest

from app.brain.gatekeeper import CognitiveGatekeeper
from app.config import Settings
from app.engine import bdi
from app.engine.economy import BREAD, TICKS_PER_HOUR
from app.engine.metrics import Ablation, EngineStats
from app.engine.simulation import WorldEngine
from app.schemas.world import DecisionAction, Desires, Intention, IntentionGoal
from tests.conftest import make_engine, run

H = TICKS_PER_HOUR


def engine(clock, ablation=Ablation(), seed=42):
    gk = CognitiveGatekeeper(Settings(brain_mode="mock", _env_file=None), clock=clock)  # type: ignore[call-arg]
    return WorldEngine(gk, seed=seed, warmup_ticks=0, ablation=ablation)


# ── Reconsideration reasons ──────────────────────────────────────────────────
def _i(status="active", goal=IntentionGoal.WORK):
    return Intention(goal=goal, plan=["work"], status=status, since_tick=0, utility=0.5, reason="r")


@pytest.mark.parametrize(
    ("intention", "kw", "survival", "expected"),
    [
        (None, {}, 0.1, "no_intention"),
        (_i("done"), {}, 0.1, "intention_done"),
        (_i("failed"), {}, 0.1, "intention_failed"),
        (_i(), {"override_changed": True}, 0.1, "cognition_nudge"),
        (_i(), {"hour_changed": True}, 0.1, "hour_boundary"),
        (_i(), {}, 0.9, "urgent_survival"),
        (_i(goal=IntentionGoal.EAT), {}, 0.9, None),  # already addressing survival: stay committed
        (_i(), {}, 0.1, None),
    ],
)
def test_reconsider_reason(intention, kw, survival, expected):
    d = Desires(survival=survival, wealth=0.3, reputation=0.3)
    args = {"hour_changed": False, "override_changed": False, **kw}
    assert bdi.reconsider_reason(intention, d, **args) == expected
    assert bdi.should_reconsider(intention, d, **args) is (expected is not None)


# ── BDI trace ────────────────────────────────────────────────────────────────
def test_trace_explains_the_current_choice(clock):
    e = make_engine(clock)
    run(e, clock, 3 * H)
    t = e.trace("a01")
    assert t is not None and t.agent_id == "a01"
    assert t.belief_error == pytest.approx(t.beliefs.perceived_bread_price - t.actual_bread_price, abs=1e-3)
    utils = [c.utility for c in t.candidates]
    assert utils == sorted(utils, reverse=True) and len(t.candidates) == len(IntentionGoal)
    assert [c.goal for c in t.candidates if c.selected] == [t.intention.goal]
    assert t.last_reconsideration is not None and t.recent_decisions
    assert e.trace("zzz") is None


def test_trace_flags_cognition_nudge(clock):
    e = make_engine(clock)
    run(e, clock, 3 * H)  # 09:00: on shift
    rt = e.rt["a01"]
    rt.override, rt.override_until = DecisionAction.REST, e.tick + H
    nudged = [c.goal for c in e.trace("a01").candidates if c.nudged]
    assert nudged == [IntentionGoal.REST]


def test_trace_is_read_only(clock):
    a, b = make_engine(clock), make_engine(clock)
    for _ in range(2 * H):
        clock.t += 0.15
        a.step()
        b.step()
        a.trace("a05")
    assert a.snapshot().model_dump_json(exclude={"cognition"}) == b.snapshot().model_dump_json(exclude={"cognition"})


# ── Metrics ──────────────────────────────────────────────────────────────────
def test_metrics_after_a_day(clock):
    e = make_engine(clock)
    run(e, clock, 24 * H)
    m = e.metrics()
    assert m.agent_ticks == 16 * 24 * H
    assert 0.99 < m.r_avoid < 1.0  # a handful of requests per 23k agent-ticks
    assert m.cognition_requests == e.gatekeeper.meter().mock_decisions_count
    assert 0 < m.intention_completion_rate <= 1 and 0 <= m.intention_nudge_rate < 1
    assert 0 <= m.food_deprivation_rate < 1 and 0 < m.trade_success_rate <= 1
    assert m.fallback_rate is None  # mock mode: no live calls wanted
    assert sum(m.reconsider_reasons.values()) == m.deliberations


def test_stats_are_checkpointed(clock):
    e = make_engine(clock)
    run(e, clock, H)
    at_1h = e.stats.agent_ticks
    run(e, clock, H)
    e.restore(H)
    assert e.stats.agent_ticks == at_1h


def test_empty_stats_rates_are_undefined():
    s = EngineStats()
    assert s.r_avoid is None and s.intention_completion_rate is None and s.trade_success_rate is None


# ── Ablations ────────────────────────────────────────────────────────────────
def test_default_ablation_is_the_full_model(clock):
    a = engine(clock)
    b = engine(clock, Ablation(bdi=True, bargaining=True, cognition=True))
    for _ in range(2 * H):
        clock.t += 0.15
        a.step()
        b.step()
    assert a.snapshot().model_dump_json(exclude={"cognition"}) == b.snapshot().model_dump_json(exclude={"cognition"})


def test_no_cognition_means_no_requests_and_no_chats(clock):
    e = engine(clock, Ablation(cognition=False))
    run(e, clock, 12 * H)
    assert e.stats.cognition_requests == 0 and not e.conversations
    assert e.gatekeeper.meter().mock_decisions_count == 0


def test_no_bargaining_means_stall_trades_only(clock):
    e = engine(clock, Ablation(bargaining=False, cognition=False))
    run(e, clock, 12 * H)
    assert e.trades and all(t.seller_id is None for t in e.trades)
    assert all(not a.bdi.beliefs.trust_scores for a in e.agents.values())


def test_no_bdi_means_perfect_information_and_no_commitment(clock):
    e = engine(clock, Ablation(bdi=False, bargaining=False, cognition=False))
    run(e, clock, 6 * H)
    price = e.economy.prices[BREAD]
    assert e.stats.reconsider_reasons["myopic"] > 0
    assert e.stats.deliberations > 6 * H * 16 * 0.5  # deliberates (almost) every awake tick
    # Beliefs equal the true price as of the agent's last deliberation (≤ one easing step stale).
    assert all(a.bdi.beliefs.perceived_bread_price == pytest.approx(price, rel=0.02) for a in e.agents.values())


def test_durative_plans_count_as_completed_once_reached(clock):
    """Work/sleep plans end in a durative step and never flip to "done"; superseding them
    after that step is completion, superseding them on the way there is abandonment."""
    e = make_engine(clock)
    run(e, clock, 24 * H)
    st = e.stats
    closed = st.intentions_completed + st.intentions_failed + st.intentions_abandoned
    assert closed > 0 and st.intention_completion_rate > 0.5
