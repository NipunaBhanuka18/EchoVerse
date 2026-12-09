"""Polish pass: rumor sentiment → trust, A*/BDI X-Ray view, guided scenarios."""

import pytest

from app.engine import game_theory as gt
from app.engine.economy import TICKS_PER_HOUR
from app.schemas.world import GodModeEvent, ShockType
from tests.conftest import make_engine, run

H = TICKS_PER_HOUR


def whisper(e, text: str, to: str = "a04"):
    e.apply_god_mode(GodModeEvent(type=ShockType.CUSTOM_RUMOR, message=text, target_agent_id=to))
    return list(e.rumors.values())[-1]


# ── Rumor sentiment ──────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "subject", "negative"),
    [
        ("Cyrus hides bread in his cellar", "a09", True),
        ("Nell Ashby is gouging the farmers", "a10", True),
        ("I heard Rhea is a fraud", "a12", True),
        ("Captain Rhea Thorn saved a cat today", "a12", False),
        ("Mara bakes the best loaves and Cyrus cheats", "a01", True),  # earliest-named resident
        ("The well water tastes odd", None, False),
        ("Prices will rise, stock up on bread", None, False),
    ],
)
def test_rumor_subject_and_sentiment(clock, text, subject, negative):
    e = make_engine(clock)
    assert e._analyse_rumor(text) == (subject, negative)


def test_negative_rumor_costs_subject_trust_per_new_holder(clock):
    e = make_engine(clock)
    r = whisper(e, "Cyrus hides bread in his cellar")
    assert r.subject_id == "a09" and r.negative
    assert e.agents["a04"].bdi.beliefs.trust_scores["a09"] == pytest.approx(gt.RUMOR_TRUST_PENALTY)
    e._propagate_rumor(e.agents["a04"], e.agents["a14"])
    assert e.agents["a14"].bdi.beliefs.trust_scores["a09"] == pytest.approx(-0.12)
    e._propagate_rumor(e.agents["a14"], e.agents["a09"])  # the subject hears it: no self-distrust
    assert "a09" not in e.agents["a09"].bdi.beliefs.trust_scores


def test_harmless_rumor_leaves_trust_alone(clock):
    e = make_engine(clock)
    whisper(e, "Nell Ashby sings beautifully")
    assert "a10" not in e.agents["a04"].bdi.beliefs.trust_scores


def test_three_rumor_holders_plus_one_betrayal_form_a_boycott(clock):
    """Three holders at −0.12 is not enough on its own; one betrayal tips the coalition."""
    e = make_engine(clock)
    whisper(e, "Cyrus is hoarding bread")
    for listener in ("a14", "a16"):
        e._propagate_rumor(e.agents["a04"], e.agents[listener])
    run(e, clock, H - e.tick % H)
    assert "a09" not in e.boycotts
    e._adjust_trust(e.agents["a04"], "a09", gt.PAYOFFS[(gt.C, gt.D)].buyer_trust_delta)
    run(e, clock, H)
    assert "a09" in e.boycotts


# ── X-Ray ─────────────────────────────────────────────────────────────────────
def test_xray_matches_the_agents_live_route(clock):
    e = make_engine(clock)
    for _ in range(3 * H):
        clock.t += 0.15
        e.step()
        moving = [a for a in e.agents.values() if e.rt[a.id].path]
        if moving:
            break
    a = moving[0]
    x = e.xray(a.id)
    rt = e.rt[a.id]
    assert x is not None and x.goal == rt.goal
    assert x.path[1:] == rt.path and x.path[-1] == rt.goal
    assert x.explored and x.explored[0] == x.path[0]  # A* expands the start first
    assert set(x.frontier).isdisjoint(x.explored)
    assert set(x.utilities) == {"eat", "work", "rest", "sleep", "socialize", "go_home"}


def test_xray_is_read_only(clock):
    a, b = make_engine(clock), make_engine(clock)
    for _ in range(2 * H):
        clock.t += 0.15
        a.step()
        b.step()
        a.xray("a01")
        a.xray("a09")
    assert a.snapshot().model_dump_json(exclude={"cognition"}) == b.snapshot().model_dump_json(exclude={"cognition"})


def test_xray_of_idle_agent_and_unknown_agent(clock):
    e = make_engine(clock)
    idle = next(a for a in e.agents.values() if not e.rt[a.id].path)
    x = e.xray(idle.id)
    assert x is not None and x.path == [] and x.goal is None
    assert e.xray("zzz") is None


# ── Guided scenarios ─────────────────────────────────────────────────────────
def test_bread_cartel_setup(clock):
    e = make_engine(clock)
    ack = e.run_scenario("bread_cartel")
    assert ack.focus_agent_id == "a09" and e.agents["a09"].personality.greed == 0.98
    r = list(e.rumors.values())[-1]
    assert r.subject_id == "a09" and r.negative and r.origin_id == "a04"
    assert e.agents["a04"].bdi.beliefs.trust_scores["a09"] == pytest.approx(-0.12)


def test_bread_cartel_leads_to_a_boycott_within_two_days(clock):
    e = make_engine(clock, warmup=True)
    e.run_scenario("bread_cartel")
    for _ in range(2 * 24 * H):
        clock.t += 0.15
        e.step()
        if "a09" in e.boycotts:
            break
    assert "a09" in e.boycotts


def test_drought_fork_points_before_the_drought(clock):
    e = make_engine(clock)
    run(e, clock, 2 * H + 17)
    ack = e.run_scenario("drought_fork")
    assert ack.fork_tick == 2 * H and ack.started_tick == 2 * H + 17
    assert any(s.type is ShockType.DROUGHT for s in e.shocks)
    e.restore(ack.fork_tick)
    assert not any(s.type is ShockType.DROUGHT for s in e.shocks)


def test_unknown_scenario(clock):
    with pytest.raises(ValueError):
        make_engine(clock).run_scenario("nope")


def test_cartel_greed_floor_defects_despite_trust():
    friendly = gt.PlayerView(greed=0.98, urgency=0.0, trust=1.0, opponent_last=None)
    assert gt.defect_probability(friendly) == gt.CARTEL_DEFECT_FLOOR
    # Below the cartel line the normal strategy applies (trust still wins).
    assert gt.defect_probability(gt.PlayerView(greed=0.94, urgency=0.0, trust=1.0, opponent_last=None)) == 0.0


def test_no_resident_starts_as_a_cartel():
    from app.engine.residents import RESIDENTS
    from app.engine.bdi import TEMPERAMENT_GREED

    assert all((r.greed if r.greed is not None else TEMPERAMENT_GREED[r.temperament]) < gt.CARTEL_GREED for r in RESIDENTS)


@pytest.mark.parametrize("start_day", [0, 2, 4])
def test_bread_cartel_boycott_from_a_mature_town(clock, start_day):
    """Regression: launched into a town where goodwill has built up, the cartel must still be boycotted."""
    e = make_engine(clock, warmup=True)
    run(e, clock, start_day * 24 * H)
    e.run_scenario("bread_cartel")
    for _ in range(2 * 24 * H):
        clock.t += 0.15
        e.step()
        if "a09" in e.boycotts:
            break
    assert "a09" in e.boycotts


def test_cartel_corners_the_market_until_boycotted(clock):
    e = make_engine(clock, warmup=True)
    e.run_scenario("bread_cartel")
    assert e.cartel == "a09"
    start = len(e.trades)
    while "a09" not in e.boycotts and e.tick < 2 * 24 * H:
        clock.t += 0.15
        e.step()
    during = [t for t in list(e.trades)[start:] if t.seller_id is not None]
    assert during and all(t.seller_id == "a09" for t in during)  # rivals were squeezed out
    assert e.cartel is None  # the boycott broke the cartel
    after = len(e.trades)
    run(e, clock, 12 * H)
    assert all(t.seller_id != "a09" for t in list(e.trades)[after:])


def test_cartel_is_part_of_the_checkpoint(clock):
    e = make_engine(clock)
    run(e, clock, H)
    e.run_scenario("bread_cartel")
    run(e, clock, H - e.tick % H)
    cp = e.tick
    assert e.timeline.get(cp) is not None
    e.restore(H)  # before the scenario
    assert e.cartel is None and e.agents["a09"].personality.greed == 0.85
