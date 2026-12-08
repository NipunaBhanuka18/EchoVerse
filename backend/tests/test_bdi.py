import pytest

from app.engine import bdi
from app.schemas.world import (
    AgentRole,
    AgentState,
    BDIState,
    Beliefs,
    DecisionAction,
    Desires,
    IntentionGoal,
    Personality,
    Temperament,
)

G = IntentionGoal


def agent(**kw) -> AgentState:
    base = dict(
        id="a01", name="Test Agent", role=AgentRole.FARMER,
        personality=Personality(temperament=Temperament.CHEERFUL, traits=["x"], bio="b", greed=0.2),
        x=0.0, y=0.0, home=(0, 0), work=(1, 1), hunger=30.0, energy=80.0, wallet=60.0,
        inventory={"bread": 0, "ore": 0},
        bdi=BDIState(beliefs=Beliefs(perceived_bread_price=4.0), desires=Desires(survival=0, wealth=0, reputation=0)),
    )
    base.update(kw)
    return AgentState(**base)


def ctx(**kw) -> bdi.Context:
    base = dict(tick=100, sleep_window=False, on_shift=False, leisure=False, has_bread=False,
                can_shop=True, bread_price=4.0, bread_base_price=4.0, override=None)
    base.update(kw)
    return bdi.Context(**base)


def test_perception_is_sharp_at_market_and_slow_elsewhere():
    b = Beliefs(perceived_bread_price=4.0)
    bdi.perceive(b, actual_bread_price=8.0, at_market=False)
    assert b.perceived_bread_price == pytest.approx(4.04)
    for _ in range(20):
        bdi.perceive(b, actual_bread_price=8.0, at_market=True)
    assert b.perceived_bread_price == pytest.approx(8.0, abs=0.05)


def test_appraise_desires():
    calm = bdi.appraise(agent(hunger=20, energy=90), bread_base_price=4.0)
    starving = bdi.appraise(agent(hunger=90, energy=90), bread_base_price=4.0)
    exhausted = bdi.appraise(agent(hunger=20, energy=3), bread_base_price=4.0)
    assert calm.survival < 0.1 < 0.9 < starving.survival
    assert exhausted.survival > 0.9
    greedy_poor = agent(wallet=5, personality=Personality(temperament=Temperament.AMBITIOUS, traits=[], bio="", greed=0.9))
    assert bdi.appraise(greedy_poor, bread_base_price=4.0).wealth > calm.wealth
    wronged = agent()
    wronged.bdi.beliefs.known_hoarders = ["a09", "a10"]
    assert bdi.appraise(wronged, bread_base_price=4.0).reputation == pytest.approx(
        bdi.appraise(agent(), bread_base_price=4.0).reputation + 0.2)
    for d in (calm, starving, exhausted):
        assert all(0 <= v <= 1 for v in d.model_dump().values())


@pytest.mark.parametrize(
    ("state", "context", "goal"),
    [
        ({}, {"sleep_window": True}, G.SLEEP),
        ({}, {"on_shift": True}, G.WORK),
        ({}, {"leisure": True}, G.SOCIALIZE),
        ({}, {}, G.GO_HOME),
        ({"hunger": 85}, {"on_shift": True}, G.EAT),
        ({"energy": 5}, {"on_shift": True}, G.REST),
        ({"hunger": 85}, {"on_shift": True, "can_shop": False}, G.WORK),  # can't eat → keep working
    ],
)
def test_deliberation_picks_highest_utility(state, context, goal):
    a = agent(**state)
    d = bdi.appraise(a, bread_base_price=4.0)
    assert bdi.deliberate(a, d, ctx(**context)).goal is goal


def test_eat_plan_depends_on_pocket():
    a = agent(hunger=85)
    d = bdi.appraise(a, bread_base_price=4.0)
    assert bdi.deliberate(a, d, ctx()).plan == ["walk_market", "trade", "eat"]
    assert bdi.deliberate(a, d, ctx(has_bread=True)).plan == ["eat"]


def test_cognition_override_is_a_bonus_not_a_command():
    a = agent()
    d = bdi.appraise(a, bread_base_price=4.0)
    nudged = bdi.deliberate(a, d, ctx(leisure=False, override=DecisionAction.WORK))
    assert nudged.goal is G.WORK and nudged.source == "cognition"
    # Gossip doesn't pull you off shift, and nothing overrides sleep.
    assert bdi.deliberate(a, d, ctx(on_shift=True, override=DecisionAction.SOCIALIZE)).goal is G.WORK
    assert bdi.deliberate(a, d, ctx(sleep_window=True, override=DecisionAction.WORK)).goal is G.SLEEP


def test_commitment_and_reconsideration():
    a = agent()
    d = bdi.appraise(a, bread_base_price=4.0)
    i = bdi.deliberate(a, d, ctx(on_shift=True))
    assert not bdi.should_reconsider(i, d, hour_changed=False, override_changed=False)
    assert bdi.should_reconsider(i, d, hour_changed=True, override_changed=False)
    assert bdi.should_reconsider(i, d, hour_changed=False, override_changed=True)
    urgent = Desires(survival=0.9, wealth=0.2, reputation=0.2)
    assert bdi.should_reconsider(i, urgent, hour_changed=False, override_changed=False)
    assert bdi.should_reconsider(None, d, hour_changed=False, override_changed=False)


def test_plan_execution_steps():
    a = agent(hunger=85)
    i = bdi.deliberate(a, bdi.appraise(a, bread_base_price=4.0), ctx())
    seen = []
    while (step := bdi.current_step(i)) is not None:
        seen.append(step)
        bdi.advance(i)
    assert seen == ["walk_market", "trade", "eat"] and i.status == "done"
