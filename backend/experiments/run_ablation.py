"""Cognitive ablation study: which layer of the neuro-symbolic stack does what?

    cd backend && uv run python -m experiments.run_ablation        # writes experiments/ablation_results.json

Four configurations, each run on the same 15 seeds (paired), 6 game days after
the 1-day warm-up, no shock, `BRAIN_MODE=mock`:

  A  Pure utility:  no BDI (perfect information, re-deliberate every tick),
                    no bargaining (stall purchases), no cognition
  B  BDI only:      beliefs + committed intentions; stall purchases; no cognition
  C  BDI + GT:      B + repeated Prisoner's-Dilemma bargaining with merchants
  D  Full hybrid:   C + gated cognition (mock brain: encounters, betrayal
                    accusations, rumor spread, intention nudges)

Each config's effect is reported against D (the shipped model) as a paired
difference with a 95% CI.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from app.engine.metrics import Ablation
from experiments.common import describe, run_world

SEEDS = tuple(range(1, 16))
DAYS = 6
CONFIGS: dict[str, Ablation] = {
    "A: Pure utility": Ablation(bdi=False, bargaining=False, cognition=False),
    "B: BDI only": Ablation(bdi=True, bargaining=False, cognition=False),
    "C: BDI + Game Theory": Ablation(bdi=True, bargaining=True, cognition=False),
    "D: Full hybrid (mock cognition)": Ablation(bdi=True, bargaining=True, cognition=True),
}
METRICS = (
    ("food_deprivation_pct", "Food Deprivation (%)", 2),
    ("trade_success_pct", "Trade Success (%)", 1),
    ("avg_trust", "Community Trust", 3),
    ("trust_opinions", "Trust Opinions", 0),
    ("intention_completion_pct", "Intention Completion (%)", 1),
    ("deliberations_per_agent_hour", "Deliberations / agent-h", 2),
    ("mean_belief_error", "Belief Error (c)", 3),
    ("cognition_requests", "Cognition Requests", 0),
)
OUT = Path(__file__).with_name("ablation_results.json")


def _job(args: tuple[str, int, int]) -> dict[str, object]:
    name, seed, days = args
    return {"config": name, "seed": seed, **run_world(seed, days=days, ablation=CONFIGS[name])}


def summarize(runs: list[dict[str, object]]) -> dict[str, object]:
    by = {(r["config"], r["seed"]): r for r in runs}
    seeds = sorted({r["seed"] for r in runs})
    full = list(CONFIGS)[-1]
    levels, paired = {}, {}
    for name in CONFIGS:
        levels[name] = {}
        paired[name] = {}
        for k, _, _ in METRICS:
            st = describe([by[(name, s)][k] for s in seeds])
            levels[name][k] = {"n": st.n, "mean": st.mean, "sd": st.sd}
            if name != full:
                d = describe([by[(name, s)][k] - by[(full, s)][k] for s in seeds])
                paired[name][k] = {"mean": d.mean, "ci95": [d.ci_lo, d.ci_hi]}
    return {"levels": levels, "paired_vs_full": paired}


def to_markdown(summary: dict[str, object], n_seeds: int, days: int) -> str:
    lv, pd = summary["levels"], summary["paired_vs_full"]
    out = ["| Configuration | " + " | ".join(lbl for _, lbl, _ in METRICS) + " |", "|---|" + "---:|" * len(METRICS)]
    for name, m in lv.items():
        out.append(f"| {name} | " + " | ".join(f"{m[k]['mean']:.{d}f} ± {m[k]['sd']:.{d}f}" for k, _, d in METRICS) + " |")
    keys = METRICS[:3] + METRICS[4:5]
    out += ["", "**Paired Δ vs. D (full hybrid)**: mean [95% CI], * = CI excludes 0", "",
            "| Configuration | " + " | ".join(f"Δ {lbl}" for _, lbl, _ in keys) + " |", "|---|" + "---:|" * len(keys)]
    for name, m in pd.items():
        if not m:
            continue
        cells = []
        for k, _, d in keys:
            lo, hi = m[k]["ci95"]
            cells.append(f"{m[k]['mean']:+.{d}f} [{lo:+.{d}f}, {hi:+.{d}f}]" + ("" if lo <= 0 <= hi else " *"))
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    out += ["", f"*{n_seeds} paired seeds, {days} game days after a 1-day warm-up, no shock, `BRAIN_MODE=mock`. "
            "Reproduce: `cd backend && uv run python -m experiments.run_ablation`.*"]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--days", type=int, default=DAYS)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--markdown", type=Path)
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    jobs = [(name, s, args.days) for name in CONFIGS for s in args.seeds]
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        runs = list(pool.map(_job, jobs))
    summary = summarize(runs)
    md = to_markdown(summary, len(args.seeds), args.days)
    print(md)
    print(f"\n{len(runs)} runs in {time.perf_counter() - started:.0f}s on {args.workers} workers")
    args.out.write_text(json.dumps({
        "config": {"seeds": args.seeds, "days": args.days, "warmup_days": 1, "brain_mode": "mock",
                   "configs": {k: {"bdi": v.bdi, "bargaining": v.bargaining, "cognition": v.cognition}
                               for k, v in CONFIGS.items()}},
        "summary": summary, "runs": runs,
    }, indent=2), encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(md, encoding="utf-8")


if __name__ == "__main__":
    main()
