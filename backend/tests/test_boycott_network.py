"""Phase 3: emergent trade boycotts and trust-network analytics."""

import pytest

from app.engine import game_theory as gt
from app.engine.economy import TICKS_PER_HOUR
from app.engine.network import build_network, polarization
from app.schemas.world import AgentRole, GodModeEvent, ShockType
from tests.conftest import make_engine, run

H = TICKS_PER_HOUR
CYRUS = "a09"


# ── Verdict (pure) ────────────────────────────────────────────────────────────
def test_boycott_constants_match_spec():
    assert gt.BOYCOTT_TRUST_THRESHOLD == -0.18
    assert gt.BOYCOTT_QUORUM == 3
    assert gt.BOYCOTT_HOURS == 24
    assert gt.RUMOR_TRUST_PENALTY == -0.12


@pytest.mark.parametrize(
    ("opinions", "expected"),
    [
        ([], False),
        ([-1.0, -1.0], False),  # below quorum: two furious victims aren't a coalition
        ([-0.2, -0.2, -0.2], True),
        ([-0.18, -0.18, -0.18], False),  # strictly below the threshold
        ([-0.5, -0.3, 0.4], False),  # a defender pulls the mean back up (-0.13)
        ([-0.5, -0.5, -0.2, 0.3], True),  # -0.225
    ],
)
def test_boycott_verdict(opinions, expected):
    v = gt.boycott_verdict(opinions)
    assert v.boycott is expected and v.voters == len(opinions)


# ── Engine integration ───────────────────────────────────────────────────────
def poison_trust(engine, merchant: str = CYRUS, n: int = 5, value: float = -0.6) -> None:
    villagers = [a for a in engine.agents.values() if a.role is not AgentRole.MERCHANT][:n]
    for v in villagers:
        v.bdi.beliefs.trust_scores[merchant] = value


def to_next_hour(engine, clock) -> None:
    run(engine, clock, H - engine.tick % H)


def test_community_distrust_triggers_boycott_and_one_news_call(clock):
    e = make_engine(clock)
    poison_trust(e)
    to_next_hour(e, clock)
    b = e.boycotts[CYRUS]
    assert b.supporters == 5 and b.avg_trust == pytest.approx(-0.6)
    assert b.expires_tick == b.started_tick + 24 * H
    run(e, clock, 2)  # the bulletin is drained on the next tick
    assert sum(1 for c in e.conversations if c.kind == "boycott") == 1
    news = [p for p in e.posts if p.kind == "news" and "Cyrus" in p.content]
    assert news and news[-1].author_role is AgentRole.JOURNALIST
    assert any(p.kind == "system" and "TRADE BOYCOTT" in p.content for p in e.posts)
    assert e.history_timeline().markers[-1].kind == "boycott"
    # Still distrusted an hour later, but no second bulletin while it's active.
    to_next_hour(e, clock)
    assert sum(1 for c in e.conversations if c.kind == "boycott") == 1


def test_villagers_refuse_to_bargain_with_boycotted_merchant(clock):
    e = make_engine(clock)
    poison_trust(e)
    to_next_hour(e, clock)
    start = len(e.trades)
    run(e, clock, 12 * H)
    new = list(e.trades)[start:]
    assert new, "expected some market activity"
    assert all(t.seller_id != CYRUS for t in new)


def test_boycotted_merchant_earns_no_commission(clock):
    e = make_engine(clock)
    poison_trust(e)
    to_next_hour(e, clock)
    cyrus = e.agents[CYRUS]
    for _ in range(6 * H):
        before = cyrus.wallet
        clock.t += 0.15
        e.step()
        if cyrus.activity.value == "working":
            # His own shift wage is fine; a commission share would be on top of it.
            assert cyrus.wallet - before <= e.economy.hourly_wage(AgentRole.MERCHANT) / H + 1e-9


def test_boycott_expires_then_grace_period(clock):
    e = make_engine(clock)
    poison_trust(e)
    to_next_hour(e, clock)
    run(e, clock, 24 * H)
    assert CYRUS not in e.boycotts  # lifted after 24 game hours…
    poison_trust(e)
    to_next_hour(e, clock)
    assert CYRUS not in e.boycotts  # …and can't re-form during the grace period
    run(e, clock, 24 * H)
    poison_trust(e, n=13)  # by now others have traded with him again; the whole village must sour
    to_next_hour(e, clock)
    assert CYRUS in e.boycotts


def test_isolated_victim_does_not_start_boycott(clock):
    e = make_engine(clock)
    poison_trust(e, n=2, value=-1.0)
    to_next_hour(e, clock)
    assert e.boycotts == {}


def test_boycott_survives_time_travel(clock):
    e = make_engine(clock)
    poison_trust(e)
    to_next_hour(e, clock)
    formed_at = e.tick
    run(e, clock, 2 * H)
    e.restore(formed_at)  # the checkpoint is taken after the hourly verdict
    assert CYRUS in e.boycotts
    e.restore(0)
    assert e.boycotts == {}


def test_warmup_never_reaches_boycott_cognition(clock):
    e = make_engine(clock, warmup=True)
    assert e.boycotts == {}
    assert e.gatekeeper.mock_decisions == 0 and not e.conversations


# ── Network analytics ─────────────────────────────────────────────────────────
def test_polarization_index():
    assert polarization([]) == 0.0
    assert polarization([0.5, 0.5, 0.5]) == 0.0  # consensus (all warm)
    assert polarization([-0.5, -0.5]) == 0.0  # consensus (all cold)
    assert polarization([1.0, -1.0]) == 1.0  # perfectly split, maximally intense
    assert polarization([0.2, -0.2]) == pytest.approx(0.2)
    assert 0 < polarization([0.8, 0.6, -0.1]) < polarization([0.8, -0.6, -0.1])


def test_network_reflects_beliefs(clock):
    e = make_engine(clock)
    a01, a02 = e.agents["a01"], e.agents["a02"]
    a01.bdi.beliefs.trust_scores = {"a02": 0.6, CYRUS: -0.8}
    a01.bdi.beliefs.known_hoarders = [CYRUS]
    a02.bdi.beliefs.trust_scores = {"a01": 0.4}
    net = e.network()
    assert len(net.nodes) == 16 and len(net.edges) == 3
    betrayal = next(x for x in net.edges if x.target == CYRUS)
    assert betrayal.betrayal and betrayal.trust == -0.8
    node = {n.id: n for n in net.nodes}
    assert node[CYRUS].reputation == -0.8 and node[CYRUS].distrusted_by == 1
    assert node["a02"].trusted_by == 1
    assert net.positive_edges == 2 and net.negative_edges == 1
    assert net.density == pytest.approx(3 / 240, abs=1e-4)
    assert net.polarization > 0


def test_rumor_cascade_is_traced(clock):
    e = make_engine(clock)
    e.apply_god_mode(GodModeEvent(type=ShockType.CUSTOM_RUMOR, message="The well is poisoned",
                                  target_agent_id="a04"))
    e._propagate_rumor(e.agents["a04"], e.agents["a14"])
    e._propagate_rumor(e.agents["a14"], e.agents["a16"])
    net = e.network()
    (path,) = net.rumor_paths
    assert path.origin_id == "a04" and path.holders == ["a04", "a14", "a16"]
    assert [(h.source, h.target) for h in path.hops] == [("a04", "a14"), ("a14", "a16")]
    relayed = {n.id: n.rumors_relayed for n in net.nodes}
    assert relayed["a04"] == 1 and relayed["a14"] == 1 and relayed["a16"] == 0


def test_network_at_past_checkpoint(clock):
    e = make_engine(clock)
    run(e, clock, H)
    e.agents["a01"].bdi.beliefs.trust_scores["a02"] = 0.9  # after the 1h checkpoint
    past = e.network(H)
    assert past is not None and past.tick == H
    assert not any(x.source == "a01" and x.trust == 0.9 for x in past.edges)
    assert any(x.source == "a01" and x.trust == 0.9 for x in e.network().edges)
    assert e.network(H + 1) is None


def test_network_is_deterministic(clock):
    a, b = make_engine(clock), make_engine(clock)
    run(a, clock, 6 * H)
    run(b, clock, 6 * H)
    assert build_network(list(a.agents.values()), [], set(), a.tick) == \
        build_network(list(b.agents.values()), [], set(), b.tick)
