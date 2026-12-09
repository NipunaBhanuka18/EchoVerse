"""Gazette headlines and God Mode sandbox tuning."""

import pytest
from pydantic import ValidationError

from app.engine.economy import BREAD, TICKS_PER_HOUR
from app.schemas.world import GodModeEvent, SandboxCommand, SandboxGrant, ShockType
from tests.conftest import make_engine, run

H = TICKS_PER_HOUR


# ── The EchoVerse Gazette ─────────────────────────────────────────────────────
def test_boycott_makes_the_front_page(clock):
    e = make_engine(clock)
    for v in [a for a in e.agents.values() if a.role.value != "merchant"][:4]:
        v.bdi.beliefs.trust_scores["a09"] = -0.6
    run(e, clock, H - e.tick % H)
    (h,) = [x for x in e.headlines if x.kind == "boycott"]
    assert "CYRUS VANTABLACK" in h.headline and h.subject_id == "a09"


def test_inflation_headline_fires_once_with_hysteresis(clock):
    e = make_engine(clock)
    base = e.economy.base_prices[BREAD]
    e.economy.prices[BREAD] = base * 2.0
    e._check_inflation()
    e._check_inflation()
    assert [h.kind for h in e.headlines] == ["inflation"]
    assert "100% ABOVE NORMAL" in e.headlines[-1].headline
    e.economy.prices[BREAD] = base * 1.6  # still elevated: no re-arm
    e._check_inflation()
    e.economy.prices[BREAD] = base * 1.9
    e._check_inflation()
    assert len(e.headlines) == 1
    e.economy.prices[BREAD] = base * 1.2  # cooled off: re-armed
    e._check_inflation()
    e.economy.prices[BREAD] = base * 1.85
    e._check_inflation()
    assert len(e.headlines) == 2


def test_rumor_reaching_five_residents_is_news(clock):
    e = make_engine(clock)
    e.apply_god_mode(GodModeEvent(type=ShockType.CUSTOM_RUMOR, message="Nell waters down the milk",
                                  target_agent_id="a04"))
    chain = ["a04", "a14", "a16", "a01", "a02"]
    for s, t in zip(chain, chain[1:], strict=False):
        e._propagate_rumor(e.agents[s], e.agents[t])
    (h,) = [x for x in e.headlines if x.kind == "rumor"]
    assert "Nell waters down the milk" in h.headline and "5 residents" in h.dek and h.subject_id == "a10"
    e._propagate_rumor(e.agents["a02"], e.agents["a03"])  # 6th believer: no repeat
    assert len([x for x in e.headlines if x.kind == "rumor"]) == 1


def test_headlines_stream_and_rewind(clock):
    e = make_engine(clock)
    run(e, clock, H)
    e.economy.prices[BREAD] = e.economy.base_prices[BREAD] * 3
    e._check_inflation()
    assert [h.kind for h in e.delta().new_headlines] == ["inflation"]
    assert e.snapshot().headlines[-1].kind == "inflation"
    e.restore(H)
    assert list(e.headlines) == [] and e._inflation_alert is False


def test_warmup_prints_no_news(clock):
    assert list(make_engine(clock, warmup=True).headlines) == []


# ── Sandbox tuning ────────────────────────────────────────────────────────────
def test_sandbox_tax_persists_and_hike_takes_precedence(clock):
    e = make_engine(clock)
    ack = e.apply_sandbox(SandboxCommand(tax_rate=0.3))
    assert ack.tax_rate == 0.3 and ack.base_tax_rate == 0.3
    run(e, clock, 30)
    assert e.economy.tax_rate == 0.3  # survives the per-tick shock refresh
    e.apply_god_mode(GodModeEvent(type=ShockType.TAX_HIKE, magnitude=45))
    run(e, clock, 2)
    assert e.economy.tax_rate == 0.45
    run(e, clock, 2 * 24 * H + 5)  # hike expires → back to the sandbox base, not 5%
    assert e.economy.tax_rate == 0.3


def test_sandbox_bread_base_price(clock):
    e = make_engine(clock)
    e.apply_sandbox(SandboxCommand(bread_base_price=8.0))
    assert e.economy.base_prices[BREAD] == 8.0
    before = e.economy.prices[BREAD]
    run(e, clock, 3 * H)
    assert e.economy.prices[BREAD] > before  # the market eases toward the new anchor


def test_sandbox_stimulus_and_fine_go_through_the_treasury(clock):
    e = make_engine(clock)
    a = e.agents["a03"]
    w0, t0 = a.wallet, e.economy.treasury
    ack = e.apply_sandbox(SandboxCommand(grant=SandboxGrant(agent_id="a03", amount=100)))
    assert a.wallet == pytest.approx(w0 + 100) and e.economy.treasury == pytest.approx(t0 - 100)
    assert ack.wallet == pytest.approx(w0 + 100, abs=0.01)
    # A fine can't push a wallet below zero.
    e.apply_sandbox(SandboxCommand(grant=SandboxGrant(agent_id="a03", amount=-500)))
    assert a.wallet == 0.0
    assert e.economy.treasury == pytest.approx(t0 + w0)  # money conserved
    assert e.history_timeline().markers[-1].kind == "sandbox"


def test_sandbox_validation():
    with pytest.raises(ValidationError):
        SandboxCommand()
    with pytest.raises(ValidationError):
        SandboxCommand(tax_rate=0.6)
    with pytest.raises(ValidationError):
        SandboxCommand(grant=SandboxGrant(agent_id="a01", amount=0))
    with pytest.raises(ValidationError):
        SandboxCommand.model_validate({"tax_rate": 0.1, "wallet": 5})


def test_sandbox_state_is_checkpointed(clock):
    e = make_engine(clock)
    run(e, clock, H)
    e.apply_sandbox(SandboxCommand(tax_rate=0.4, bread_base_price=6))
    e.restore(H)
    assert e.base_tax == 0.05 and e.economy.base_prices[BREAD] == 4.0 and e.economy.tax_rate == 0.05
