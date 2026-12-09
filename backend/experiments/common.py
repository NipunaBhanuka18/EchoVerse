"""Shared harness for the EchoVerse experiments (deterministic, mock brain, $0).

One *run* = a fresh `WorldEngine` with the production one-day warm-up, an
optional God Mode shock applied at t = 0 (Day 1 06:00), then `days` game days.
The cognition clock is a fake monotonic clock advanced 0.15 s per tick, so
cooldown-gated cognition is reproducible: the same (scenario, seed, ablation,
code) always yields the same numbers.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from app.brain.gatekeeper import CognitiveGatekeeper
from app.config import Settings
from app.engine.economy import BREAD, TICKS_PER_HOUR
from app.engine.metrics import FULL, Ablation
from app.engine.simulation import WorldEngine
from app.schemas.world import GodModeEvent, ShockType, TradeOutcome

RECOVERY_BAND = 1.10  # recovered once bread is back within +10% of its t=0 price
BETRAYALS = (TradeOutcome.SELLER_DEFECTED, TradeOutcome.BUYER_DEFECTED)

# Two-sided 95% Student-t critical values t(0.975, df).
_T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262,
         10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110,
         18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060,
         26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042}


@dataclass(frozen=True)
class Stat:
    n: int
    mean: float
    sd: float
    ci_lo: float
    ci_hi: float

    def fmt(self, d: int = 2) -> str:
        return f"{self.mean:.{d}f} ± {self.sd:.{d}f}"

    def fmt_ci(self, d: int = 2) -> str:
        sig = "" if self.ci_lo <= 0 <= self.ci_hi else " *"
        return f"{self.mean:+.{d}f} [{self.ci_lo:+.{d}f}, {self.ci_hi:+.{d}f}]{sig}"


def describe(values: Sequence[float]) -> Stat:
    """Mean, sample SD and a 95% t-interval for the mean."""
    vals = [float(v) for v in values]
    n = len(vals)
    if n == 0:
        return Stat(0, math.nan, math.nan, math.nan, math.nan)
    mean = statistics.fmean(vals)
    sd = statistics.stdev(vals) if n > 1 else 0.0
    half = _T975.get(n - 1, 1.96) * sd / math.sqrt(n) if n > 1 else 0.0
    return Stat(n, mean, sd, mean - half, mean + half)


def run_world(seed: int, *, shock: ShockType | None = None, days: int = 6, ablation: Ablation = FULL,
              warmup_ticks: int = 24 * TICKS_PER_HOUR) -> dict[str, float | int | None]:
    t = [0.0]
    settings = Settings(brain_mode="mock", _env_file=None)  # type: ignore[call-arg]
    engine = WorldEngine(CognitiveGatekeeper(settings, clock=lambda: t[0]), seed=seed,
                         warmup_ticks=warmup_ticks, ablation=ablation)
    if shock is not None:
        engine.apply_god_mode(GodModeEvent(type=shock))

    base = engine.economy.base_prices[BREAD]
    p0 = engine.economy.prices[BREAD]
    hourly_price: list[float] = []
    hourly_gini: list[float] = []
    games = betrayals = 0
    boycotts: set[tuple[str, int]] = set()
    for _ in range(days * 24 * TICKS_PER_HOUR):
        t[0] += 0.15
        engine.step()
        for tr in engine._new_trades:
            if tr.outcome is not TradeOutcome.STALL:
                games += 1
                betrayals += tr.outcome in BETRAYALS
        for pt in engine._new_points:
            hourly_price.append(pt.bread_price)
            hourly_gini.append(pt.gini)
        boycotts.update((b.merchant_id, b.started_tick) for b in engine.boycotts.values())
        engine._drain_pending()

    peak_h = max(range(len(hourly_price)), key=lambda h: (hourly_price[h], -h))
    peak = hourly_price[peak_h]
    if peak <= RECOVERY_BAND * p0:
        recovery: int | None = 0
    else:
        recovery = next((h - peak_h for h in range(peak_h + 1, len(hourly_price))
                         if hourly_price[h] <= RECOVERY_BAND * p0), None)  # None = censored
    opinions = [v for a in engine.agents.values() for v in a.bdi.beliefs.trust_scores.values()]
    st = engine.stats
    return {
        "bread_inflation_pct": 100 * (statistics.fmean(hourly_price) / base - 1),
        "peak_bread_price": peak,
        "time_to_peak_h": peak_h + 1,  # hourly samples start at hour 1
        "recovery_h": recovery,
        "gini_end": hourly_gini[-1],
        "gini_exposure": statistics.fmean(hourly_gini),
        "avg_trust": statistics.fmean(opinions) if opinions else 0.0,
        "trust_opinions": len(opinions),
        "betrayal_rate_pct": 100 * betrayals / games if games else 0.0,
        "bargaining_rounds": games,
        "boycotts": len(boycotts),
        "mean_belief_error": st.mean_belief_error,
        "intention_completion_pct": 100 * (st.intention_completion_rate or 0.0),
        "food_deprivation_pct": 100 * (st.food_deprivation_rate or 0.0),
        "trade_success_pct": 100 * (st.trade_success_rate or 0.0),
        "deliberations_per_agent_hour": st.deliberations / (st.agent_ticks / TICKS_PER_HOUR),
        "cognition_requests": st.cognition_requests,
        "r_avoid": st.r_avoid,
        "intention_nudge_pct": 100 * (st.intention_nudge_rate or 0.0),
    }
