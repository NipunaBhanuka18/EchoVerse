"""The experiment harness must be reproducible (it backs the README tables)."""

import math

import pytest

from app.engine.metrics import Ablation
from experiments import run_ablation, run_benchmark
from experiments.common import describe, run_world


def test_run_is_deterministic_and_complete():
    a = run_benchmark.run_one("Drought", 42, days=1, warmup_ticks=0)
    b = run_benchmark.run_one("Drought", 42, days=1, warmup_ticks=0)
    assert a == b
    for k, *_ in run_benchmark.LEVELS:
        assert k in a
    assert a["peak_bread_price"] >= 0 and 1 <= a["time_to_peak_h"] <= 24
    assert 0 <= a["gini_exposure"] <= 1 and a["bargaining_rounds"] > 0


def test_paired_summary_and_ci():
    runs = [run_benchmark.run_one(sc, s, days=1, warmup_ticks=0)
            for sc in ("Baseline", "Drought") for s in (1, 2, 3)]
    summary = run_benchmark.summarize(runs)
    d = summary["paired_vs_baseline"]["Drought"]["bread_inflation_pct"]
    deltas = [next(r for r in runs if r["scenario"] == "Drought" and r["seed"] == s)["bread_inflation_pct"]
              - next(r for r in runs if r["scenario"] == "Baseline" and r["seed"] == s)["bread_inflation_pct"]
              for s in (1, 2, 3)]
    assert d["n"] == 3 and d["mean"] == pytest.approx(sum(deltas) / 3)
    assert d["ci95"][0] <= d["mean"] <= d["ci95"][1]
    md = run_benchmark.to_markdown(summary, 3, 1)
    assert "Paired effects" in md and "| Drought |" in md


def test_describe_uses_student_t():
    st = describe([1.0, 2.0, 3.0])
    assert st.mean == 2.0 and st.sd == 1.0
    assert st.ci_hi - st.mean == pytest.approx(4.303 / math.sqrt(3))  # t(0.975, df=2)
    assert describe([]).n == 0


def test_ablation_configs_differ_where_they_should():
    a = run_world(5, days=1, warmup_ticks=0, ablation=run_ablation.CONFIGS["A: Pure utility"])
    c = run_world(5, days=1, warmup_ticks=0, ablation=Ablation(cognition=False))
    assert a["trust_opinions"] == 0 and a["bargaining_rounds"] == 0 and a["cognition_requests"] == 0
    assert c["bargaining_rounds"] > 0 and c["cognition_requests"] == 0
    assert a["deliberations_per_agent_hour"] > c["deliberations_per_agent_hour"]
