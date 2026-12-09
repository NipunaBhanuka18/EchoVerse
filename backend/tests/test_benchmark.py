"""The multi-seed benchmark must be reproducible (it backs the README table)."""

from experiments.run_benchmark import METRICS, SCENARIOS, run_one, summarize, to_markdown


def test_benchmark_run_is_deterministic():
    a = run_one("Drought", 42, days=1, warmup_ticks=0)
    b = run_one("Drought", 42, days=1, warmup_ticks=0)
    assert a == b
    assert a.bargaining_rounds > 0 and 0 <= a.gini <= 1 and -1 <= a.avg_trust <= 1


def test_benchmark_summary_table():
    runs = [run_one("Baseline", s, days=1, warmup_ticks=0) for s in (42, 101)]
    table = to_markdown(summarize(runs), (42, 101), 1)
    header = table.splitlines()[0]
    assert all(label in header for _, label, _ in METRICS)
    assert "| Baseline |" in table and "±" in table
    assert set(SCENARIOS) == {"Baseline", "Drought", "Stimulus", "Gold Rush"}
