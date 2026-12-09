"""30-seed paired benchmark for EchoVerse (deterministic, mock brain, $0).

    cd backend && uv run python -m experiments.run_benchmark                 # writes experiments/results.json
    uv run python -m experiments.run_benchmark --seeds 1 2 3 --days 2       # quick look

Design: every seed is run under every scenario (Baseline, Drought, Stimulus,
Gold Rush), so shock effects are estimated as *paired* differences
Δ_s = metric(shock, s) − metric(Baseline, s), which removes seed-to-seed
variance. Each Δ is reported as mean with a 95% Student-t confidence interval
(* = interval excludes 0). Metric definitions: docs/TECHNICAL_REPORT.md §5.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from app.schemas.world import ShockType
from experiments.common import describe, run_world

SEEDS = tuple(range(1, 31))
DAYS = 6
SCENARIOS: dict[str, ShockType | None] = {
    "Baseline": None,
    "Drought": ShockType.DROUGHT,
    "Stimulus": ShockType.STIMULUS,
    "Gold Rush": ShockType.GOLD_RUSH,
}
# (key, label, decimals) in table order.
LEVELS = (
    ("bread_inflation_pct", "Bread Inflation (%)", 1),
    ("peak_bread_price", "Peak Bread (c)", 2),
    ("time_to_peak_h", "Time-to-Peak (h)", 1),
    ("recovery_h", "Recovery (h)", 1),
    ("gini_exposure", "Gini Exposure", 3),
    ("avg_trust", "Avg Trust", 3),
    ("betrayal_rate_pct", "Betrayal Rate (%)", 1),
    ("boycotts", "Boycotts", 2),
    ("mean_belief_error", "Belief Error (c)", 3),
    ("intention_completion_pct", "Intention Completion (%)", 1),
)
OUT = Path(__file__).with_name("results.json")


def run_one(scenario: str, seed: int, days: int = DAYS, warmup_ticks: int = 1440) -> dict[str, object]:
    return {"scenario": scenario, "seed": seed,
            **run_world(seed, shock=SCENARIOS[scenario], days=days, warmup_ticks=warmup_ticks)}


def _job(args: tuple[str, int, int]) -> dict[str, object]:
    return run_one(*args)


def summarize(runs: list[dict[str, object]]) -> dict[str, object]:
    by = {(r["scenario"], r["seed"]): r for r in runs}
    seeds = sorted({r["seed"] for r in runs})
    levels: dict[str, dict[str, object]] = {}
    paired: dict[str, dict[str, object]] = {}
    for sc in SCENARIOS:
        rows = [by[(sc, s)] for s in seeds if (sc, s) in by]
        levels[sc] = {}
        for key, _, _ in LEVELS:
            vals = [r[key] for r in rows if r[key] is not None]
            st = describe(vals)
            levels[sc][key] = {"n": st.n, "mean": st.mean, "sd": st.sd}
        levels[sc]["recovery_censored"] = sum(r["recovery_h"] is None for r in rows)
        if sc == "Baseline":
            continue
        paired[sc] = {}
        for key, _, _ in LEVELS:
            deltas = [by[(sc, s)][key] - by[("Baseline", s)][key] for s in seeds
                      if (sc, s) in by and ("Baseline", s) in by
                      and by[(sc, s)][key] is not None and by[("Baseline", s)][key] is not None]
            st = describe(deltas)
            paired[sc][key] = {"n": st.n, "mean": st.mean, "sd": st.sd, "ci95": [st.ci_lo, st.ci_hi]}
    return {"levels": levels, "paired_vs_baseline": paired}


def to_markdown(summary: dict[str, object], n_seeds: int, days: int) -> str:
    lv, pd = summary["levels"], summary["paired_vs_baseline"]
    cols = LEVELS[:7]
    out = ["**Levels** (mean ± SD across seeds)", "",
           "| Scenario | " + " | ".join(lbl for _, lbl, _ in cols) + " |",
           "|---|" + "---:|" * len(cols)]
    for sc, m in lv.items():
        cells = []
        for k, _, d in cols:
            cell = f"{m[k]['mean']:.{d}f} ± {m[k]['sd']:.{d}f}"
            if k == "recovery_h" and m["recovery_censored"]:
                cell += f" ({m['recovery_censored']} censored)"
            cells.append(cell)
        out.append(f"| {sc} | " + " | ".join(cells) + " |")
    cog = LEVELS[7:]
    out += ["", "| Scenario | " + " | ".join(lbl for _, lbl, _ in cog) + " |", "|---|" + "---:|" * len(cog)]
    for sc, m in lv.items():
        out.append(f"| {sc} | " + " | ".join(f"{m[k]['mean']:.{d}f} ± {m[k]['sd']:.{d}f}" for k, _, d in cog) + " |")
    keys = ("bread_inflation_pct", "peak_bread_price", "recovery_h", "gini_exposure", "avg_trust",
            "betrayal_rate_pct", "mean_belief_error", "intention_completion_pct")
    labels = {k: lbl for k, lbl, _ in LEVELS}
    dec = {k: d for k, _, d in LEVELS}
    out += ["", "**Paired effects** Δ = shock − Baseline (same seed): mean [95% CI], * = CI excludes 0", "",
            "| Shock | " + " | ".join(f"Δ {labels[k]}" for k in keys) + " |", "|---|" + "---:|" * len(keys)]
    for sc, m in pd.items():
        cells = []
        for k in keys:
            lo, hi = m[k]["ci95"]
            sig = "" if lo <= 0 <= hi else " *"
            d = dec[k]
            cells.append(f"{m[k]['mean']:+.{d}f} [{lo:+.{d}f}, {hi:+.{d}f}]{sig}")
        out.append(f"| {sc} | " + " | ".join(cells) + " |")
    out += ["", f"*{n_seeds} paired seeds, {days} game days each after a 1-day warm-up, `BRAIN_MODE=mock`. "
            "Reproduce: `cd backend && uv run python -m experiments.run_benchmark`.*"]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--days", type=int, default=DAYS)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--markdown", type=Path, help="also write the tables to this file")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    jobs = [(sc, s, args.days) for sc in SCENARIOS for s in args.seeds]
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        runs = list(pool.map(_job, jobs))  # results come back in job order → deterministic file
    elapsed = time.perf_counter() - started
    summary = summarize(runs)
    md = to_markdown(summary, len(args.seeds), args.days)
    print(md)
    print(f"\n{len(runs)} runs in {elapsed:.0f}s on {args.workers} workers")
    args.out.write_text(json.dumps({
        "config": {"seeds": args.seeds, "days": args.days, "warmup_days": 1, "brain_mode": "mock",
                   "scenarios": list(SCENARIOS), "recovery_band": 1.10},
        "summary": summary, "runs": runs,
    }, indent=2), encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(md, encoding="utf-8")


if __name__ == "__main__":
    main()
