"""Reproducible multi-seed benchmark for EchoVerse (deterministic, mock brain, $0).

    cd backend && uv run python -m experiments.run_benchmark            # markdown table to stdout
    uv run python -m experiments.run_benchmark --json results.json      # also dump raw per-run data

Every run is a fresh `WorldEngine` with the production one-day warm-up, a
fake monotonic clock (so cognition cooldowns are reproducible) and
`BRAIN_MODE=mock`. A shock, if any, is applied at Day 1 06:00 and the world
then runs for `DAYS` game days. Same seed + same code ⇒ identical numbers.

Metrics (one value per run; the table reports mean ± sample std across seeds):

* **Bread inflation (%)**: mean hourly bread price over the run, relative to
  the base price: `100 · (mean(price) / base − 1)`.
* **Wealth Gini**: Gini of all wallets at the end of the run.
* **Avg trust**: mean of every directed trust opinion at the end (−1 … +1).
* **Betrayal rate (%)**: share of bargaining rounds (excluding plain stall
  purchases) where one side defected on a cooperator.
* **Emergent boycotts**: trade boycotts formed during the run.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from dataclasses import asdict, dataclass

from app.brain.gatekeeper import CognitiveGatekeeper
from app.config import Settings
from app.engine.economy import BREAD, TICKS_PER_HOUR, gini
from app.engine.simulation import WorldEngine
from app.schemas.world import GodModeEvent, ShockType, TradeOutcome

SEEDS = (42, 101, 202, 303, 404)
DAYS = 6
SCENARIOS: dict[str, ShockType | None] = {
    "Baseline": None,
    "Drought": ShockType.DROUGHT,
    "Stimulus": ShockType.STIMULUS,
    "Gold Rush": ShockType.GOLD_RUSH,
}
METRICS = (
    ("bread_inflation_pct", "Bread Inflation (%)", 1),
    ("gini", "Wealth Gini", 3),
    ("avg_trust", "Avg Trust", 3),
    ("betrayal_rate_pct", "Betrayal Rate (%)", 1),
    ("boycotts", "Emergent Boycotts", 1),
)
BETRAYALS = (TradeOutcome.SELLER_DEFECTED, TradeOutcome.BUYER_DEFECTED)


@dataclass(frozen=True)
class RunResult:
    scenario: str
    seed: int
    bread_inflation_pct: float
    gini: float
    avg_trust: float
    betrayal_rate_pct: float
    boycotts: int
    bargaining_rounds: int


def run_one(scenario: str, seed: int, days: int = DAYS, warmup_ticks: int = 24 * TICKS_PER_HOUR) -> RunResult:
    t = [0.0]
    settings = Settings(brain_mode="mock", _env_file=None)  # type: ignore[call-arg]
    engine = WorldEngine(CognitiveGatekeeper(settings, clock=lambda: t[0]), seed=seed, warmup_ticks=warmup_ticks)
    shock = SCENARIOS[scenario]
    if shock is not None:
        engine.apply_god_mode(GodModeEvent(type=shock))

    prices: list[float] = []
    games = betrayals = 0
    boycotts: set[tuple[str, int]] = set()
    for _ in range(days * 24 * TICKS_PER_HOUR):
        t[0] += 0.15
        engine.step()
        for tr in engine._new_trades:
            if tr.outcome is not TradeOutcome.STALL:
                games += 1
                betrayals += tr.outcome in BETRAYALS
        boycotts.update((b.merchant_id, b.started_tick) for b in engine.boycotts.values())
        engine._drain_pending()
        if engine.tick % TICKS_PER_HOUR == 0:
            prices.append(engine.economy.prices[BREAD])

    base = engine.economy.base_prices[BREAD]
    opinions = [v for a in engine.agents.values() for v in a.bdi.beliefs.trust_scores.values()]
    return RunResult(
        scenario=scenario,
        seed=seed,
        bread_inflation_pct=round(100 * (statistics.fmean(prices) / base - 1), 3),
        gini=round(gini([a.wallet for a in engine.agents.values()]), 4),
        avg_trust=round(statistics.fmean(opinions), 4) if opinions else 0.0,
        betrayal_rate_pct=round(100 * betrayals / games, 3) if games else 0.0,
        boycotts=len(boycotts),
        bargaining_rounds=games,
    )


def summarize(results: list[RunResult]) -> dict[str, dict[str, tuple[float, float]]]:
    out: dict[str, dict[str, tuple[float, float]]] = {}
    for scenario in SCENARIOS:
        rows = [r for r in results if r.scenario == scenario]
        if not rows:
            continue
        out[scenario] = {}
        for key, _, _ in METRICS:
            vals = [float(getattr(r, key)) for r in rows]
            out[scenario][key] = (statistics.fmean(vals), statistics.stdev(vals) if len(vals) > 1 else 0.0)
    return out


def to_markdown(summary: dict[str, dict[str, tuple[float, float]]], seeds: tuple[int, ...], days: int) -> str:
    head = "| Scenario | " + " | ".join(label for _, label, _ in METRICS) + " |"
    sep = "|---|" + "---:|" * len(METRICS)
    lines = [head, sep]
    for scenario, stats in summary.items():
        cells = [f"{stats[k][0]:.{d}f} ± {stats[k][1]:.{d}f}" for k, _, d in METRICS]
        lines.append(f"| {scenario} | " + " | ".join(cells) + " |")
    lines.append("")
    lines.append(f"*Mean ± sample std over {len(seeds)} seeds {list(seeds)}, {days} game days each, "
                 "`BRAIN_MODE=mock`, production warm-up. Reproduce with "
                 "`cd backend && uv run python -m experiments.run_benchmark`.*")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--days", type=int, default=DAYS)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    ap.add_argument("--json", help="also write raw per-run results to this path")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # "±" on Windows consoles

    started = time.perf_counter()
    results = []
    for scenario in SCENARIOS:
        for seed in args.seeds:
            r = run_one(scenario, seed, args.days)
            results.append(r)
            print(f"  {scenario:<10} seed {seed:>3}: infl {r.bread_inflation_pct:+7.2f}%  gini {r.gini:.3f}  "
                  f"trust {r.avg_trust:+.3f}  betrayal {r.betrayal_rate_pct:5.1f}%  boycotts {r.boycotts}",
                  flush=True)
    print(f"\n{len(results)} runs in {time.perf_counter() - started:.0f}s\n")
    print(to_markdown(summarize(results), tuple(args.seeds), args.days))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump([asdict(r) for r in results], f, indent=2)


if __name__ == "__main__":
    main()
