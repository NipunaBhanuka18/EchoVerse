import asyncio

import pytest
from pydantic import ValidationError

from app.brain import mock_brain
from app.brain.gatekeeper import CognitiveGatekeeper
from app.brain.gemini_brain import LLMReply, build_prompt
from app.brain.situation import Situation
from app.config import Settings
from app.schemas.world import (
    AgentDecision,
    AgentRole,
    DecisionAction,
    GodModeEvent,
    ShockType,
    Temperament,
)


def situation(**kw) -> Situation:
    base = dict(
        kind="encounter", tick=100, day=1, hour=9,
        speaker_id="a04", speaker_name="Pip Haldane", role=AgentRole.FARMER,
        temperament=Temperament.GOSSIPY, traits=["chatty"], bio="Knows everyone.",
        hunger=30.0, energy=80.0, wallet=50.0, bread_in_pocket=1, mood="content",
        partner_id="a05", partner_name="Garrick Stone", partner_role=AgentRole.MINER,
        bread_price=4.0, bread_base_price=4.0, ore_price=6.0, ore_base_price=6.0, tax_rate=0.05,
    )
    base.update(kw)
    return Situation(**base)


# ── AgentDecision contract ───────────────────────────────────────────────────
def test_agent_decision_forbids_extra_fields_and_coordinates():
    with pytest.raises(ValidationError):
        AgentDecision.model_validate(
            {"action": "work", "dialogue": "hi", "social_post": None, "trust_delta": 0, "x": 3, "y": 4}
        )
    with pytest.raises(ValidationError):
        AgentDecision.model_validate({"action": "teleport", "dialogue": "hi", "trust_delta": 0})
    with pytest.raises(ValidationError):
        AgentDecision.model_validate({"action": "work", "dialogue": "hi", "trust_delta": 5})


def test_agent_decision_json_schema_is_closed():
    schema = AgentDecision.model_json_schema()
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == {"action", "dialogue", "social_post", "trust_delta"}


# ── Mock brain ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("temperament", list(Temperament))
@pytest.mark.parametrize("role", list(AgentRole))
def test_mock_returns_valid_structured_decision(temperament, role):
    d = mock_brain.decide(situation(temperament=temperament, role=role))
    assert isinstance(d, AgentDecision)
    AgentDecision.model_validate_json(d.model_dump_json())  # round-trips under the strict schema


def test_mock_is_deterministic():
    s = situation()
    assert mock_brain.decide(s) == mock_brain.decide(s)
    assert {mock_brain.decide(s).model_dump_json() for _ in range(10)}.__len__() == 1


def test_mock_reacts_to_needs_and_prices():
    starving = mock_brain.decide(situation(hunger=90, wallet=100, temperament=Temperament.STOIC))
    assert starving.action is DecisionAction.BUY_FOOD
    broke = mock_brain.decide(situation(hunger=90, wallet=0.5, temperament=Temperament.STOIC))
    assert broke.action is DecisionAction.COMPLAIN and broke.social_post
    inflation = mock_brain.decide(situation(bread_price=10.0, temperament=Temperament.GRUMPY))
    assert inflation.action is DecisionAction.COMPLAIN and inflation.social_post


def test_mock_gossip_spreads_rumor():
    d = mock_brain.decide(situation(rumor_to_share="The mine is cursed"))
    assert d.action is DecisionAction.SPREAD_RUMOR
    assert "The mine is cursed" in d.dialogue


@pytest.mark.parametrize("shock", list(ShockType))
def test_mock_shock_reactions(shock):
    d = mock_brain.decide(situation(
        kind="shock", shock=shock, partner_id=None, partner_name=None, partner_role=None,
        role=AgentRole.JOURNALIST, shock_message="The mayor is hiding gold",
    ))
    assert d.social_post  # journalists always file a story
    assert d.trust_delta == 0.0


def test_god_mode_rumor_requires_message():
    with pytest.raises(ValidationError):
        GodModeEvent(type=ShockType.CUSTOM_RUMOR)
    with pytest.raises(ValidationError):
        GodModeEvent(type=ShockType.DROUGHT, bogus=1)  # type: ignore[call-arg]


def test_prompt_contains_context_but_no_engine_internals():
    p = build_prompt(situation(rumor_to_share="Bread is poisoned"))
    assert "Pip Haldane" in p and "Garrick Stone" in p and "Bread is poisoned" in p
    assert "a04" not in p


# ── Gatekeeper ───────────────────────────────────────────────────────────────
def mk_settings(**kw) -> Settings:
    return Settings(_env_file=None, **kw)  # type: ignore[call-arg]


def test_pair_cooldown(clock):
    gk = CognitiveGatekeeper(mk_settings(encounter_cooldown_s=30), clock=clock)
    assert gk.try_encounter("a01", "a02", newly_met=True)
    clock.t = 10
    assert not gk.try_encounter("a02", "a01", newly_met=True)  # order-insensitive
    assert gk.gated_cooldown == 1
    clock.t = 31
    assert gk.try_encounter("a01", "a02", newly_met=True)


def test_mock_mode_resolves_inline_at_zero_cost(clock):
    gk = CognitiveGatekeeper(mk_settings(brain_mode="mock"), clock=clock)
    gk.submit(situation())
    out = gk.drain()
    assert len(out) == 1 and out[0].source == "mock"
    m = gk.meter()
    assert m.llm_calls_count == 0 and m.estimated_cost_usd == 0 and m.mock_decisions_count == 1


def test_gemini_without_key_falls_back(clock):
    gk = CognitiveGatekeeper(mk_settings(brain_mode="gemini", gemini_api_key=None), clock=clock)
    assert not gk.live and gk.meter().effective_mode == "mock"
    assert "GEMINI_API_KEY" in (gk.meter().fallback_reason or "")


class FakeGemini:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[str] = []
        self.fail = fail

    async def decide(self, s: Situation, model: str) -> LLMReply:
        self.calls.append(model)
        await asyncio.sleep(0)
        if self.fail:
            raise RuntimeError("quota")
        return LLMReply(
            decision=AgentDecision(action=DecisionAction.WORK, dialogue="Back to it.", trust_delta=0.1),
            prompt_tokens=1_000_000, output_tokens=1_000_000,
        )


async def test_gemini_calls_are_metered(clock):
    fake = FakeGemini()
    gk = CognitiveGatekeeper(mk_settings(brain_mode="gemini", llm_call_budget=10), clock=clock, gemini=fake)
    gk.submit(situation())
    gk.submit(situation(), smart=True)
    assert gk.drain() == []  # never blocks the tick: results arrive later
    await asyncio.sleep(0.01)
    out = gk.drain()
    assert {r.source for r in out} == {"gemini"}
    # Both tiers default to flash-lite (gemini-3.5-flash free tier is only 20 requests/day)…
    assert fake.calls == ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite"]
    m = gk.meter()
    assert m.llm_calls_count == 2 and m.calls_remaining == 8
    assert m.estimated_cost_usd == pytest.approx(2 * (0.30 + 2.50))  # …and are billed at flash-lite prices


async def test_distinct_smart_model_uses_smart_prices(clock):
    fake = FakeGemini()
    gk = CognitiveGatekeeper(mk_settings(brain_mode="gemini", gemini_model_smart="gemini-3.5-flash"),
                             clock=clock, gemini=fake)
    gk.submit(situation(), smart=True)
    await asyncio.sleep(0.01)
    gk.drain()
    assert fake.calls == ["gemini-3.5-flash"]
    assert gk.meter().estimated_cost_usd == pytest.approx(1.50 + 9.00)


async def test_budget_exhaustion_degrades_to_mock(clock):
    fake = FakeGemini()
    gk = CognitiveGatekeeper(mk_settings(brain_mode="gemini", llm_call_budget=1), clock=clock, gemini=fake)
    gk.submit(situation())
    gk.submit(situation(tick=101))
    await asyncio.sleep(0.01)
    sources = sorted(r.source for r in gk.drain())
    assert sources == ["gemini", "mock"]
    assert len(fake.calls) == 1 and gk.meter().gated_by_budget == 1


async def test_llm_failure_degrades_to_mock(clock):
    gk = CognitiveGatekeeper(mk_settings(brain_mode="gemini"), clock=clock, gemini=FakeGemini(fail=True))
    gk.submit(situation())
    await asyncio.sleep(0.01)
    out = gk.drain()
    assert len(out) == 1 and out[0].source == "mock"
    assert gk.meter().llm_errors == 1
    assert "quota" in (gk.meter().last_error or "")


def test_error_messages_are_redacted():
    from app.brain.gatekeeper import _redact

    msg = _redact("403 for url https://x/v1?key=AIzaSyA1234567890abcdefghijklmnop&alt=sse")
    assert "AIza" not in msg and "<redacted>" in msg


# ── Phase 2: betrayal cognition & thinking indicator ─────────────────────────
@pytest.mark.parametrize("temperament", list(Temperament))
def test_mock_betrayal_is_an_accusation(temperament):
    d = mock_brain.decide(situation(kind="betrayal", temperament=temperament,
                                    grievance="Charged me 2.80c extra for bread."))
    assert d.action is DecisionAction.COMPLAIN and d.trust_delta < 0
    if temperament is not Temperament.STOIC:
        assert d.social_post and "Garrick Stone" in d.social_post


def test_betrayal_prompt_mentions_grievance():
    p = build_prompt(situation(kind="betrayal", grievance="Short-changed me 1.40c"))
    assert "cheated" in p and "Short-changed me 1.40c" in p


def test_betrayal_cooldown_is_per_victim_and_defector(clock):
    gk = CognitiveGatekeeper(mk_settings(encounter_cooldown_s=30), clock=clock)
    assert gk.try_betrayal("a01", "a09")
    assert not gk.try_betrayal("a01", "a09")
    assert gk.try_betrayal("a09", "a01")  # the other direction is a different grievance
    clock.t = 31
    assert gk.try_betrayal("a01", "a09")


async def test_thinking_lists_agents_awaiting_llm(clock):
    gk = CognitiveGatekeeper(mk_settings(brain_mode="gemini"), clock=clock, gemini=FakeGemini())
    gk.submit(situation(speaker_id="a07"))
    assert gk.meter().thinking == ["a07"]
    await asyncio.sleep(0.01)
    assert gk.meter().thinking == []


# ── Gemini wire schema (regression: 400 "Unknown name additional_properties") ──
def test_gemini_wire_schema_is_accepted_by_developer_api():
    from google import genai
    from google.genai import _transformers as t

    from app.brain.gemini_brain import AgentDecisionWire

    client = genai.Client(api_key="offline-check")  # no request is sent
    dumped = t.t_schema(client, AgentDecisionWire).model_dump(exclude_none=True)

    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from keys(v)
        elif isinstance(o, list):
            for v in o:
                yield from keys(v)

    assert "additional_properties" not in set(keys(dumped))
    assert set(dumped["properties"]) == {"action", "dialogue", "social_post", "trust_delta"}


def test_gemini3_request_uses_thinking_level_not_budget():
    """Regression: Gemini 3.x answers 400 INVALID_ARGUMENT to `thinkingBudget: 0`."""
    from google import genai
    from google.genai import _common
    from google.genai.models import _GenerateContentParameters_to_mldev

    from app.brain.gemini_brain import build_config

    client = genai.Client(api_key="offline-check")  # no request is sent
    wire = _GenerateContentParameters_to_mldev(
        client._api_client, {"model": "gemini-3.5-flash-lite", "contents": "hi", "config": build_config()}
    )
    body = _common.encode_unserializable_types(_common.convert_to_dict(wire))  # what goes on the wire
    thinking = {k.replace("_", "").lower(): getattr(v, "value", v) for k, v in body["generationConfig"]["thinkingConfig"].items()}
    assert thinking == {"thinkinglevel": "MINIMAL"}  # no thinkingBudget, in either key casing


def test_default_models_are_gemini_35():
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert (s.gemini_model_fast, s.gemini_model_smart) == ("gemini-3.5-flash-lite", "gemini-3.5-flash-lite")


def test_wire_model_mirrors_strict_contract():
    from app.brain.gemini_brain import AgentDecisionWire

    strict, wire = AgentDecision.model_fields, AgentDecisionWire.model_fields
    assert strict.keys() == wire.keys()
    for name in strict:
        assert strict[name].annotation == wire[name].annotation
        assert strict[name].metadata == wire[name].metadata
    # The wire twin alone would accept junk; the strict re-validation is what rejects it.
    junk = {"action": "work", "dialogue": "hi", "trust_delta": 0, "x": 3}
    AgentDecisionWire.model_validate(junk)
    with pytest.raises(ValidationError):
        AgentDecision.model_validate(junk)


# ── Phase 3: boycott bulletin & neural telemetry ─────────────────────────────
def test_mock_boycott_bulletin_is_news():
    d = mock_brain.decide(situation(kind="boycott", grievance="6 villagers distrust Garrick Stone."))
    assert d.social_post and "Garrick Stone" in d.social_post and d.trust_delta == 0.0
    assert mock_brain.decide(situation(kind="boycott", grievance="x")) == mock_brain.decide(
        situation(kind="boycott", grievance="x"))


def test_boycott_prompt():
    p = build_prompt(situation(kind="boycott", grievance="5 villagers distrust them."))
    assert "trade boycott" in p and "5 villagers distrust them." in p and "bumped into" not in p


class SlowFake(FakeGemini):
    def __init__(self, clock, **kw) -> None:
        super().__init__(**kw)
        self.clock = clock

    async def decide(self, s: Situation, model: str) -> LLMReply:
        self.clock.t += 0.75  # 750 ms on the injected clock
        return await super().decide(s, model)


async def test_telemetry_records_live_calls(clock):
    gk = CognitiveGatekeeper(mk_settings(brain_mode="gemini"), clock=clock, gemini=SlowFake(clock))
    gk.submit(situation(kind="betrayal", grievance="g"))
    await asyncio.sleep(0.01)
    (rec,) = gk.telemetry().calls
    assert rec.status == "ok" and rec.trigger == "betrayal" and rec.tier == "fast"
    assert rec.model == "gemini-3.5-flash-lite" and rec.latency_ms == pytest.approx(750)
    assert rec.prompt_tokens == 1_000_000 and rec.cost_usd == pytest.approx(0.30 + 2.50)
    assert rec.action is DecisionAction.WORK and rec.nudged_goal is not None and rec.nudged_goal.value == "work"


async def test_telemetry_records_failures_redacted(clock):
    class LeakyFail(FakeGemini):
        async def decide(self, s, model):
            raise RuntimeError("bad key=AIzaSyA1234567890abcdefghijklmnop")

    gk = CognitiveGatekeeper(mk_settings(brain_mode="gemini"), clock=clock, gemini=LeakyFail())
    gk.submit(situation(), smart=True)
    await asyncio.sleep(0.01)
    (rec,) = gk.telemetry().calls
    assert rec.status == "error" and rec.tier == "smart" and rec.action is None
    assert "AIza" not in (rec.error or "") and gk.telemetry().meter.llm_errors == 1


def test_mock_decisions_are_not_logged_as_calls(clock):
    gk = CognitiveGatekeeper(mk_settings(brain_mode="mock"), clock=clock)
    gk.submit(situation())
    assert gk.telemetry().calls == []


def test_cost_comparison_vs_naive_every_tick_loop(clock):
    gk = CognitiveGatekeeper(mk_settings(brain_mode="mock"), clock=clock)
    for _ in range(4):
        gk.submit(situation())
    sv = gk.savings(engine_ticks=1000, agents=16)
    assert sv.naive_calls == 16_000 and sv.cognition_requests == 4 and sv.live_calls == 0
    assert sv.per_call_basis == "reference"
    assert sv.per_call_usd == pytest.approx((250 * 0.30 + 70 * 2.50) / 1e6)
    assert sv.naive_cost_usd == pytest.approx(16_000 * sv.per_call_usd, rel=1e-3)
    assert sv.calls_avoided_pct == pytest.approx(100 * (1 - 4 / 16_000), abs=1e-3)
    assert sv.cost_saved_pct == 100.0
    assert gk.savings(0, 16).calls_avoided_pct == 100.0


async def test_cost_comparison_uses_measured_cost_per_call(clock):
    gk = CognitiveGatekeeper(mk_settings(brain_mode="gemini"), clock=clock, gemini=FakeGemini())
    gk.submit(situation())
    await asyncio.sleep(0.01)
    sv = gk.savings(engine_ticks=100, agents=16)
    assert sv.per_call_basis == "measured" and sv.per_call_usd == pytest.approx(0.30 + 2.50)
    assert sv.cost_saved_pct == pytest.approx(100 * (1 - 1 / 1600), abs=1e-3)
