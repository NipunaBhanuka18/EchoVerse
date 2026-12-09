"""Bit-for-bit deterministic replay proof (BRAIN_MODE=mock).

Protocol:
  1. run the production engine (with warm-up) to Hour 24 → checkpoint C24;
  2. continue to Hour 48 and record the full state (S48);
  3. restore C24 and replay to Hour 48 → S48';
  4. assert S48 == S48' component by component (RNG streams, coordinates,
     wallets, beliefs, trust matrices, market) and as one SHA-256 digest.

A second test injects a shock at the restored Hour 24 and proves the
counterfactual future diverges, i.e. the equality above is not vacuous.
"""

from __future__ import annotations

import copy
import hashlib
import json

import pytest

from app.engine.economy import BREAD, ORE, TICKS_PER_HOUR
from app.schemas.world import GodModeEvent, ShockType
from tests.conftest import make_engine, run

H = TICKS_PER_HOUR


def components(e) -> dict[str, object]:
    """Every piece of state the tick reads or writes, in canonical form (deep-copied:
    a snapshot must not alias live lists such as A* paths that the tick mutates)."""
    eco = e.economy
    return copy.deepcopy({
        "tick": e.tick,
        "rng": repr(e.rng.getstate()),
        "trade_rng": repr(e.trade_rng.getstate()),
        "coordinates": {a.id: (a.x, a.y) for a in e.agents.values()},
        "wallets": {a.id: a.wallet for a in e.agents.values()},
        "bodies": {a.id: (a.hunger, a.energy, a.activity.value, dict(a.inventory)) for a in e.agents.values()},
        "beliefs": {a.id: a.bdi.beliefs.model_dump(mode="json") for a in e.agents.values()},
        "trust_matrix": {a.id: dict(sorted(a.bdi.beliefs.trust_scores.items())) for a in e.agents.values()},
        "intentions": {a.id: a.bdi.intention.model_dump(mode="json") if a.bdi.intention else None
                       for a in e.agents.values()},
        "desires": {a.id: a.bdi.desires.model_dump() for a in e.agents.values()},
        "memories": {a.id: list(a.memories) for a in e.agents.values()},
        "market": {
            "prices": dict(eco.prices), "supply": dict(eco.supply), "orders": dict(eco.recent_orders),
            "unmet": dict(eco.unmet), "treasury": eco.treasury, "tax": eco.tax_rate,
            "money_factor": eco.money_factor, "gdp_hours": list(eco._gdp_hours),
        },
        "runtime": {k: (rt.path, rt.goal, rt.override, rt.override_until, rt.talk_until, rt.busy_until,
                        rt.trade_retry_at, rt.leisure_spot, sorted(rt.hoarder_seen.items()))
                    for k, rt in e.rt.items()},
        "trade_memory": {f"{k[0]}|{k[1]}": [sorted(m.items()) for m in v] for k, v in sorted(e.trade_memory.items())},
        "logs": [p.model_dump_json() for p in e.history] + [t.model_dump_json() for t in e.trades]
                + [c.model_dump_json() for c in e.conversations] + [p.model_dump_json() for p in e.posts],
        "rumors": [r.model_dump_json() for r in e.rumors.values()],
        "boycotts": [b.model_dump_json() for b in e.boycotts.values()],
        "shocks": [s.model_dump_json() for s in e.shocks],
        "seq": e._seq,
    })


def digest(state: dict[str, object]) -> str:
    return hashlib.sha256(json.dumps(state, sort_keys=True, default=repr).encode()).hexdigest()


@pytest.fixture
def day_two(clock):
    """Production engine (with warm-up) run to Hour 48; returns (engine, S24, S48)."""
    e = make_engine(clock, warmup=True)
    run(e, clock, 24 * H)
    s24 = components(e)
    run(e, clock, 24 * H)
    return e, s24, components(e)


def test_restore_reproduces_hour_24_exactly(day_two):
    e, s24, _ = day_two
    assert e.restore(24 * H) is not None
    assert components(e) == s24


def test_replay_to_hour_48_is_bit_for_bit_identical(day_two, clock):
    e, _, s48 = day_two
    e.restore(24 * H)
    run(e, clock, 24 * H)  # the wall clock keeps moving forward: cooldowns are rebased, not replayed
    replay = components(e)
    for key in ("rng", "trade_rng", "coordinates", "wallets", "beliefs", "trust_matrix", "market"):
        assert replay[key] == s48[key], f"replay diverged in {key}"
    assert replay == s48
    assert digest(replay) == digest(s48)
    # Not vacuous: the day actually did things.
    assert len(s48["logs"]) > 50 and any(s48["trust_matrix"].values())


def test_counterfactual_shock_diverges(day_two, clock):
    e, _, s48 = day_two
    e.restore(24 * H)
    e.apply_god_mode(GodModeEvent(type=ShockType.DROUGHT))
    run(e, clock, 24 * H)
    cf = components(e)
    assert digest(cf) != digest(s48)
    assert cf["market"]["prices"][BREAD] != s48["market"]["prices"][BREAD]
    assert cf["market"]["supply"][BREAD] < s48["market"]["supply"][BREAD]  # halved farm output
    assert cf["market"]["prices"][ORE] != s48["market"]["prices"][ORE] or cf["wallets"] != s48["wallets"]
    # …and the divergence is causal: replaying again *without* the shock still matches.
    e.restore(24 * H)
    run(e, clock, 24 * H)
    assert digest(components(e)) == digest(s48)


@pytest.mark.parametrize("seed", [1, 2, 7])
@pytest.mark.parametrize("hour", [13, 37])
def test_replay_is_exact_at_busy_daytime_checkpoints(clock, seed, hour):
    """Regression: daytime checkpoints straddle live encounters. Replays used to diverge
    (24/30 cases) because restore reset cognition cooldowns, dropped pending mock
    decisions, and captured mid-tick. Cooldown ages and pending results are now
    checkpointed and rebased, and elapsed time is quantized (30 s = 200 × 0.15 s)."""
    from app.brain.gatekeeper import CognitiveGatekeeper
    from app.config import Settings
    from app.engine.simulation import WorldEngine

    e = WorldEngine(CognitiveGatekeeper(Settings(brain_mode="mock", _env_file=None), clock=clock),  # type: ignore[call-arg]
                    seed=seed, warmup_ticks=24 * H)
    run(e, clock, hour * H)
    run(e, clock, 5 * H)
    reference = digest(components(e))
    e.restore(hour * H)
    run(e, clock, 5 * H)
    assert digest(components(e)) == reference


def test_gatekeeper_state_round_trip_rebases_cooldowns(clock):
    from app.brain.gatekeeper import CognitiveGatekeeper
    from app.config import Settings

    gk = CognitiveGatekeeper(Settings(brain_mode="mock", _env_file=None), clock=clock)  # type: ignore[call-arg]
    clock.t = 100.0
    assert gk.try_encounter("a01", "a02", newly_met=True)
    clock.t = 110.0
    saved = gk.export_state()  # pair is 10 s into its 30 s cooldown
    clock.t = 5000.0
    gk.import_state(saved)
    clock.t = 5019.95
    assert not gk.try_encounter("a01", "a02", newly_met=True)  # 29.95 s elapsed in the old timeline
    clock.t = 5020.0
    assert gk.try_encounter("a01", "a02", newly_met=True)  # exactly 30 s: off cooldown
