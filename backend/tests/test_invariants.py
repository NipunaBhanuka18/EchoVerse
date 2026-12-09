"""State invariants stated in docs/TECHNICAL_REPORT.md §2, checked on real runs."""

import pytest

from app.engine import game_theory as gt
from app.engine.economy import BREAD, ORE, TICKS_PER_HOUR
from app.schemas.world import GodModeEvent, SandboxCommand, SandboxGrant, ShockType
from tests.conftest import make_engine

H = TICKS_PER_HOUR


def money(e) -> float:
    """Σ wallets + treasury − exogenous export revenue: must be constant."""
    return sum(a.wallet for a in e.agents.values()) + e.economy.treasury - e.economy.export_revenue_total


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_money_is_conserved_and_state_stays_in_bounds(clock, seed):
    from app.brain.gatekeeper import CognitiveGatekeeper
    from app.config import Settings
    from app.engine.simulation import WorldEngine

    e = WorldEngine(CognitiveGatekeeper(Settings(brain_mode="mock", _env_file=None), clock=clock),  # type: ignore[call-arg]
                    seed=seed, warmup_ticks=24 * H)
    m0 = money(e)
    events = {
        6 * H: lambda: e.apply_god_mode(GodModeEvent(type=ShockType.STIMULUS, magnitude=40)),
        12 * H: lambda: e.apply_god_mode(GodModeEvent(type=ShockType.DROUGHT)),
        18 * H: lambda: e.apply_sandbox(SandboxCommand(tax_rate=0.3, grant=SandboxGrant(agent_id="a03", amount=75))),
        20 * H: lambda: e.apply_sandbox(SandboxCommand(grant=SandboxGrant(agent_id="a07", amount=-500))),
        30 * H: lambda: e.run_scenario("bread_cartel"),
    }
    for t in range(3 * 24 * H):
        if t in events:
            events[t]()
        clock.t += 0.15
        e.step()
        if t % 37 == 0:
            for a in e.agents.values():
                assert 0 <= a.hunger <= 100 and 0 <= a.energy <= 100
                assert a.wallet >= 0
                assert all(-1 <= v <= 1 for v in a.bdi.beliefs.trust_scores.values())
                assert a.inventory[BREAD] >= 0
            for r in (BREAD, ORE):
                base = e.economy.base_prices[r]
                assert 0.25 * base - 1e-9 <= e.economy.prices[r] <= 25 * base + 1e-9
                assert e.economy.supply[r] >= 0
    assert money(e) == pytest.approx(m0, abs=1e-6)  # transfers only; exports are the one source


def test_commission_without_merchants_stays_in_treasury():
    from app.engine.economy import Economy

    eco = Economy()
    eco._sales_this_tick = 100.0
    t0 = eco.treasury
    assert eco.take_merchant_commission(recipients=0) == 0.0
    assert eco.treasury == t0 and eco._sales_this_tick == 0.0
    eco._sales_this_tick = 100.0
    assert eco.take_merchant_commission(recipients=2) == pytest.approx(8.0)


@pytest.mark.parametrize(("lam", "u"), [(0.5, 0.0), (1.0, 0.1), (4.0, 0.3)])
def test_bargaining_is_a_strict_prisoners_dilemma(lam, u):
    """With per-player utility U = Δcoins/V + λ·Δtrust (V = fair basket cost) and u = value of
    the trade lost in a deadlock, the payoffs satisfy T > R > P > S and 2R > T + S whenever
    0 < λ < 0.35/0.08 and u < 0.35 + 0.10·λ (docs/TECHNICAL_REPORT.md §3)."""
    surplus = gt.SURPLUS
    R = lam * gt.FAIR_TRUST                                   # (C, C)
    T = surplus + lam * 0.0                                   # I defect on a cooperator
    S = -surplus + lam * gt.BETRAYAL_TRUST                    # I cooperate, I'm defected on
    P = -u + lam * gt.DEADLOCK_TRUST                          # (D, D): no trade
    assert T > R > P > S
    assert 2 * R > T + S
    # The derived bounds match the constants.
    assert surplus / gt.FAIR_TRUST == pytest.approx(4.375)
    assert lam < surplus / gt.FAIR_TRUST and u < surplus + (gt.DEADLOCK_TRUST - gt.BETRAYAL_TRUST) * lam


def test_payoff_table_matches_the_dilemma_structure():
    C, D = gt.C, gt.D
    cc, cd, dc, dd = (gt.PAYOFFS[k] for k in ((C, C), (C, D), (D, C), (D, D)))
    assert cc.price_multiplier == 1.0 and dd.price_multiplier is None
    assert cd.price_multiplier == pytest.approx(1 + gt.SURPLUS) and dc.price_multiplier == pytest.approx(1 - gt.SURPLUS)
    assert cd.buyer_trust_delta == dc.seller_trust_delta == gt.BETRAYAL_TRUST  # the sucker's grievance
    assert cd.seller_trust_delta == dc.buyer_trust_delta == 0.0              # the defector feels nothing
