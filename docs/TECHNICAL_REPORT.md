# EchoVerse-Sim: Technical Report

*A deterministic, neuro-symbolic multi-agent social and economic simulation with
event-triggered LLM cognition.*

This report states what the system guarantees, how those guarantees are
tested, how the bargaining game and the cognitive gatekeeper are specified,
and where the model is deliberately stylized. Every number below comes from
code in this repository and can be reproduced with the commands in §7.

---

## 1. Model summary

| Layer | Implementation | Runs |
|---|---|---|
| World | 24×16 tile grid, 5 zones, weighted 4-connected A\* (`engine/map_grid.py`) | every tick, $0 |
| Bodies | hunger +0.07/tick awake (+0.035 asleep), energy −0.05/−0.08 (work)/+0.2 (sleep); a loaf restores 35 hunger | every tick |
| Minds | BDI: perceive → appraise → reconsider → deliberate; committed multi-step plans (`engine/bdi.py`) | every tick, $0 |
| Market | supply/demand pricing law with easing and clamps, price-indexed wages, tax, treasury (`engine/economy.py`) | every tick |
| Bargaining | repeated Prisoner's Dilemma between buyer and merchant (`engine/game_theory.py`) | per purchase |
| Society | directed trust in [−1, 1], rumors with hop provenance, emergent boycotts | event-driven |
| Cognition | `CognitiveGatekeeper` → mock templates or Gemini; returns only `AgentDecision` | rare, gated |

One tick is one game minute. 16 residents (4 farmers, 4 miners, 3 merchants,
3 guards, 2 journalists). Base prices: bread 4c, ore 6c. Base tax 5%.
Treasury starts at 500c. Production runs start with a silent one-day warm-up
(no cognition) so Day 1 opens at steady state.

## 2. State invariants

Each invariant is asserted by the listed test on real multi-day runs.

| # | Invariant | Test |
|---|---|---|
| I1 | **Bit-for-bit replay.** Restoring the checkpoint at hour *h* and running to hour *h′* (mock brain) reproduces the original timeline exactly: both RNG streams, coordinates, wallets, beliefs, trust matrices, intentions, runtime paths, market state, and all logs. SHA-256 digests are equal | `test_deterministic_replay.py` (Hour 24 → 48, plus 6 daytime checkpoints across 3 seeds) |
| I2 | **Counterfactual sensitivity.** Injecting a shock after the restore changes the future (digests differ, bread supply drops). Replaying again without it returns to the original digest | `test_counterfactual_shock_diverges` |
| I3 | **Money conservation.** `Σ wallets + treasury − export_revenue_total` is constant. Ore exports are the only exogenous money; wages, purchases, bargaining surplus, commission, stimulus, taxes, sandbox grants/fines, visitor purses (`Economy.grant`), departing visitors' estates (`Economy.absorb_estate`) and nudge stimuli are transfers | `test_invariants.py::test_money_is_conserved_…` (3 seeds × 3 days with stimulus, drought, sandbox, cartel); `test_visitors.py` (10 spawns with 6 recycled over 2 days; a day of nudges; treasury-clamped stimulus) |
| I4 | **Bounds.** hunger, energy ∈ [0, 100]; trust ∈ [−1, 1]; wallets ≥ 0; inventory ≥ 0; supply ≥ 0; price ∈ [0.25×, 25×] base | same test, sampled every 37 ticks |
| I5 | **LLM boundary.** Cognition can only return `AgentDecision {action, dialogue, social_post, trust_delta}` (strict Pydantic, `extra="forbid"`), never coordinates, prices or money. Its only behavioral effect is +`OVERRIDE_BONUS` (0.4) on one BDI option for one game hour, and it can't override sleep | `test_brain.py`, `test_bdi.py` |
| I6 | **Instrumentation neutrality.** Metric counters are write-only, and the default ablation is the full model | `test_default_ablation_is_the_full_model`, `test_xray_is_read_only`, `test_trace_is_read_only` |
| I7 | **Visitor-input neutrality.** With no visitors, the trajectory is the original one. Spawns and nudges take no RNG draws, so a world with visitors still replays bit-for-bit from its checkpoints. A market nudge never overrides the sleep window and needs the coins for bread | `test_spawn_consumes_no_world_rng_and_keeps_replay_bit_for_bit`, `test_market_nudge_never_beats_sleep_and_needs_coins` |
| I8 | **Session isolation.** Each session's world is a clone of one pre-warmed template, bit-identical to a fresh engine from the seed; worlds share no state except the LLM ledger | `test_sessions.py` (`test_a_new_session_is_a_fresh_world_from_the_default_seed`, `test_sessions_are_isolated_over_http`) |

**Defects found while proving these.** Writing the proofs surfaced three real
bugs, now fixed and regression-tested:

1. **Replay divergence (I1).** 24 of 30 replays (10 seeds × 3 checkpoint
   hours) diverged from the original timeline. Three causes:
   - restore *reset* cognition cooldowns instead of restoring them;
   - mock decisions resolved but not yet applied were dropped;
   - checkpoints were taken mid-tick.

   A fourth, subtler cause: cooldowns are exact tick multiples (30 s = 200 ×
   0.15 s), so `now − last < 30` sat on a floating-point knife-edge. The same
   elapsed time computed from different absolute clock offsets rounded
   differently. Fixes: end-of-tick capture, cooldown *ages* checkpointed and
   rebased on restore, pending decisions checkpointed, µs-quantized elapsed
   time. Result: 30/30 bit-identical. The headline test (Hour 24, 06:00) had
   passed even before the fixes, because the town is asleep then. Only the
   daytime checkpoints exposed the bug.
2. **Money leak (I3).** Merchant commission was deducted from the treasury
   even when no merchant was on duty to receive it: **−12.44 coins destroyed
   per 6 game days**. It now stays in the treasury. Drift is 0.0000.
3. **Rounding asymmetry (I3/I4).** Sandbox grants debited the treasury by an
   unrounded amount but credited a rounded wallet (conservation error
   ~10⁻⁵). A full fine could also round past the balance (wallet −3·10⁻⁵).
   Transfers now move the identical exact value.

## 3. The bilateral bargaining game

Every bread purchase with a merchant on duty is one round of a repeated game.
Moves are chosen simultaneously. Outcomes (`PAYOFFS` in `game_theory.py`):

| buyer \\ seller | Cooperate | Defect |
|---|---|---|
| **Cooperate** | fair price (×1.00); trust +0.08 / +0.08 | buyer pays ×1.35 (seller pockets 0.35); buyer trust −0.25, seller 0 |
| **Defect** | buyer pays ×0.65 (seller covers 0.35); buyer 0, seller trust −0.25 | deadlock, no trade; trust −0.15 / −0.15 |

**Utility model.** For either player, let *V* be the fair basket cost and
score a round as `U = Δcoins / V + λ·Δtrust` (λ > 0 is the weight on the
relationship), and let *u* ≥ 0 be the value of the trade lost in a deadlock.
Then, symmetrically for buyer and seller:

- T (defect on a cooperator) = +0.35
- R (mutual cooperation) = 0.08·λ
- P (mutual defection) = −u − 0.15·λ
- S (cooperate, get defected on) = −0.35 − 0.25·λ

The round is a **strict Prisoner's Dilemma** (T > R > P > S and 2R > T + S) iff:

- T > R ⇔ λ < 0.35 / 0.08 = **4.375** (the relationship isn't worth more than the temptation)
- R > P holds for all λ, u ≥ 0 (strict when either is positive)
- P > S ⇔ **u < 0.35 + 0.10·λ** (a lost trade hurts less than being cheated)
- 2R > T + S ⇔ 0.16λ > −0.25λ ⇔ **λ > 0**

Note that **in money alone (λ = 0) the off-diagonal is zero-sum** (T + S = 0 =
2R). It's the trust term that makes mutual cooperation strictly efficient.
`test_bargaining_is_a_strict_prisoners_dilemma` checks the inequalities for
λ ∈ {0.5, 1, 4}.

**Strategy** (`choose_move`): Tit-for-Tat with forgiveness, tilted by
personality.

- `P(defect) = clip(0.45·greed + 0.35·urgency − 0.5·trust − 0.25, 0, 0.9)` on a
  fresh or post-cooperation round.
- After the opponent defected, retaliate unless a forgiveness draw succeeds
  (`P = clip(0.15 + 0.25·max(trust, 0) + 0.2·(1 − greed), 0, 0.8)`).
- Exactly two RNG draws per move on a dedicated stream, so branches never
  shift the sequence.
- Scenario-only: a merchant with greed ≥ 0.95 defects with probability ≥ 0.75
  (the "cartel floor"; no resident starts there).

**Coalitions.** Hourly, the villagers holding an opinion of a merchant vote.
If at least 3 hold one and their mean trust is below −0.18, the merchant is
boycotted for 24 h (no bargaining, no commission), followed by a 24 h grace
period. A damaging rumor costs its subject 0.12 trust per new believer.

## 4. The cognitive gatekeeper

The tick never awaits. It may only *request* cognition, on four triggers:

1. a proximity encounter (radius 1.15 tiles) whose pair is off its 30 s
   cooldown, with both agents off their 8 s cooldown;
2. a market betrayal (per-grievance 30 s cooldown);
3. a God Mode shock (≤ 3 reactors);
4. one Herald bulletin per new boycott.

Live calls are capped by `LLM_CALL_BUDGET` and `LLM_MAX_INFLIGHT`. Anything
over a cap, and every failure, is served by the deterministic mock brain.
Cooldowns and pending decisions belong to each world (they are checkpointed
with it), while the Gemini client, both caps and the cost meter live in one
process-wide `CognitionLedger` that every session's gatekeeper shares (§9), so
the caps bound the whole deployment, not each visitor. Visitor nudges (§9) are
not cognition and never reach the gatekeeper.

**Metrics** (`GET /api/v1/metrics`, computed from `EngineStats` and the meter):

| Metric | Definition | Measured (full hybrid, mock, 15 seeds × 6 days) |
|---|---|---|
| **R_avoid** | `1 − cognition_requests / agent_ticks`: share of agent-ticks that needed no cognition (a naive agent loop has R_avoid = 0) | **99.73%** (373 ± 11 requests per 138,240 agent-ticks) |
| **Fallback rate** | live mode only: `(gated_by_budget + gated_by_inflight + llm_errors) / (llm_calls + gated_by_budget + gated_by_inflight)`. Undefined in mock mode, where every request is mock by design | n/a (mock) |
| **Intention-nudge rate** | share of adopted intentions whose winning utility included a cognition `OVERRIDE_BONUS` | **6.9% ± 0.9% of adopted intentions** |

The live-mode cost of a request was measured once on `gemini-3.5-flash-lite`
at 243 input / 71 output tokens (~1.5 s). The cost model and its reference
call are documented in `brain/gatekeeper.py`.

## 5. Experiments

### 5.1 Protocol

- **Benchmark** (`experiments/run_benchmark.py`): 30 seeds (1–30) × {Baseline,
  Drought, Stimulus, Gold Rush}, 6 game days after the warm-up, shock applied
  at t = 0.
- **Ablation** (`experiments/run_ablation.py`): 15 seeds (1–15) × 4
  configurations, 6 days, no shock.

Each seed is run under every condition, so effects are **paired differences**
Δₛ = metric(condition, s) − metric(reference, s), reported as mean with a 95%
Student-t CI (df = n − 1). In the tables, * marks a CI that excludes 0. No
multiple-comparison correction is applied, so read the intervals as
descriptive.

### 5.2 Metric definitions

| Metric | Definition |
|---|---|
| Bread inflation | `100 · (mean hourly bread price / base − 1)` over the run |
| Peak bread / time-to-peak | max hourly price, and the hour it first occurs |
| Recovery time | hours from the peak until the price first returns to ≤ 1.10 × its t = 0 value (0 if the peak never exceeds that band; *censored* if it never returns) |
| Gini exposure | `(1/T) Σₜ Gini_t` over hourly samples of wallet inequality |
| Avg trust | mean of all directed trust opinions at the end of the run |
| Betrayal rate | share of bargaining rounds (stall purchases excluded) where one side defected on a cooperator |
| Mean belief error | `(1/N) Σ |P_perceived − P_actual|` over all agent-ticks (coins) |
| Intention completion | share of closed intentions that reached "done", or were superseded only after reaching their final durative step (work, sleep, …) |
| Food deprivation | share of agent-ticks with hunger ≥ 80 |
| Trade success | purchase attempts that obtained bread |

### 5.3 Ablation configurations

| | BDI (beliefs + commitment) | Bargaining (repeated PD) | Gated cognition |
|---|---|---|---|
| **A** Pure utility | no: perfect price information, re-deliberates every tick | no: stall purchases | no |
| **B** BDI only | yes | no | no |
| **C** BDI + Game Theory | yes | yes | no |
| **D** Full hybrid | yes | yes | yes (mock) |

Results and their reading are in the README (*Empirical Simulation Results*).
Raw per-run data: `backend/experiments/results.json` and
`ablation_results.json`.

## 6. Assumptions

- **A single consumable** (bread) and one export good (ore). There are no
  firms, capital, credit or savings decisions.
- **The treasury is the market maker.** It sells bread at the posted price,
  pays wages (net of tax) and commission, and receives exports. It may run a
  deficit, and nothing in agents' decisions reads it.
- **The pricing law** `price = base × demand / max(supply, 1)`, eased by 1.5%
  per tick toward target and clamped to [0.25×, 25×] base. Demand is a
  baseline × √(money supply / initial) plus decaying memories of recent and
  unmet orders.
- **Wages are price-indexed** for farmers and miners (×[0.5, 4] of their
  output's price ratio). Supply responds to price within [0.75×, 1.4×].
- **Trust enters bargaining linearly** (−0.5·trust in `P(defect)`), and payoff
  and trust constants are hand-set, not estimated from data.
- **Mock cognition** is a deterministic template policy (CRC32-selected). The
  ablation's "full hybrid" therefore measures *gated cognition with a
  deterministic policy*, not a language model.

## 7. Reproducibility

```bash
cd backend
uv run pytest                                  # includes the replay proof and invariants
uv run python -m experiments.run_benchmark     # → experiments/results.json (120 runs, ~1.5 min on 16 cores)
uv run python -m experiments.run_ablation      # → experiments/ablation_results.json (60 runs)
```

- **Mock mode is deterministic.** Given the same code, seed and
  configuration, results are bit-identical. Runs are independent, so the
  process-pool parallelism can't change them. This holds on a given
  platform: CPython's `random.Random` (Mersenne Twister) is stable, and
  identical IEEE-754 float operations are assumed.
- **Live Gemini runs are stochastic.** Sampling is non-deterministic, network
  latency decides which tick a reply is applied on, cooldowns are wall-clock,
  and quota or timeout failures fall back to mock. Live runs are for
  demonstration. Every quantitative claim in this repository is from mock mode.
- **Benchmarks involve no visitor sessions.** The experiment scripts build engines directly, with
  zero visitor residents and no nudges, so their trajectories are the ones reported above (I7).

## 8. Limitations of the stylized economy

- **Extreme intraday spikes.** Even the baseline peaks at ~2.9× base on
  breakfast rushes, and drought peaks reach ~18× base (the clamp is 25×).
  The market is thin (16 agents, a 2-loaf basket) and prices react
  every tick. Means and Gini exposure are robust to this; peak and recovery
  numbers should be read as properties of this toy market.
- **Boycotts are rare without a scenario.** In the 120 benchmark runs, no
  boycott formed. Buyers route around distrusted merchants, which caps how far
  community trust falls. The guided *Bread Cartel* scenario models market
  cornering explicitly to make the mechanism observable.
- **Layers cost welfare.** In the ablation, food deprivation rises from
  0.2% (A) to 1.9% (D). Commitment delays eating until a plan step allows it,
  bargaining adds failed trades, and conversations pause agents for 30
  ticks. The hybrid is a model of social behavior, not a welfare optimizer.
- **Small, homogeneous population.** 16 hand-authored residents. Effects
  are not claimed to transfer to larger populations.
- **No external validation.** Constants are hand-set for plausible dynamics
  and have not been fitted to empirical data.

## 9. Interactive sandbox: sessions, visitors and nudges

These features sit around the model; none of them changes the results above.

**Session lifecycle** (`app/sessions.py`).

1. A request names its world with `X-Session-Id` (or `?session_id=` for the SSE stream). Absent
   means the shared `"default"` world; anything outside `[A-Za-z0-9_-]{1,64}` is a 400.
2. **Create.** At startup the manager builds one template engine (the only full one-day warm-up,
   ~1.3 s) and stores its world state as a *pristine* snapshot. A new session is a deep copy of the
   template (~10 ms) with its own gatekeeper, at 1×, unpaused (I8). `reset()` restores the pristine
   copy instead of warming up again.
3. **Run.** A session world ticks only while its stream has a subscriber.
4. **Evict / expire.** At most 25 worlds: when full, the least-recently-active world without a viewer
   goes first (with every world watched, the oldest goes). A sweeper (every 30 s) drops worlds idle
   for 10 minutes. A dropped world's streams receive `close`, so clients reconnect to a fresh world.
5. **Spend.** All gatekeepers share one `CognitionLedger` (§4); each world's telemetry lists only its
   own calls, and its savings report uses its own share of the spend.

**Visitor residents** (`POST /api/v1/residents/spawn`).

- Ids are `v01, v02, …`, never reused; founders `a01–a16` can't be recycled. At most 4 visitors per
  world; the oldest moves out first.
- A visitor gets a home in the Residential zone, an odd-checkerboard workplace in their role's zone,
  temperament *cheerful* with greed 0.4, a 60c purse granted by the treasury, and an intention
  deliberated at once for the current hour. Placement and vitals come from `zlib.crc32` of the id
  (no RNG draws).
- Moving out returns the whole wallet (any sign, unrounded) through `Economy.absorb_estate` and
  removes every reference to the resident: trust scores, cheat memories (kept in step with their
  expiry timers), bargaining history, bubbles, boycott and grace period. Money conservation (I3) holds
  through spawn and recycle.
- Each visitor's purse is added to the money-supply reference used by the demand law, so a
  treasury-funded newcomer doesn't read as inflation. With zero visitors the reference is unchanged.

**Nudges** (`POST /api/v1/residents/{id}/nudge`).

| Action | Mechanism | Guards |
|---|---|---|
| `market` | `bdi.Context.nudge_market` adds `NUDGE_BONUS = 1.0` to *eat* (above work ≤ 0.9 and rest ≤ 0.95) and keeps the full market plan with bread in pocket. The engine re-deliberates immediately (or as soon as a conversation ends); BDI still chooses. Clears after one trade or 3 game hours | not in the sleep window; only if the resident can afford a loaf; counted as reconsideration reason `visitor_nudge`, never as cognition |
| `rumor` | Reuses `_propagate_rumor` with the nearest awake resident within 4 tiles. A resident with nothing new for that listener passes on one of 6 fixed, name-free town rumors (created once each, never negative) | the listener's trust refusal rule (< −0.3) applies; the gossip pool bounds rumor growth |
| `stimulus` | `Economy.grant(min(50, max(0, treasury)))` | never overdraws the treasury |

Each resident can receive each nudge once per half game hour (30 ticks of game time, so a paused
world can't be spammed); repeats get a 429. Nudges are external input like God Mode shocks: they
never call an LLM and never draw from either RNG.

