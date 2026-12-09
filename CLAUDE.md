# CLAUDE.md: EchoVerse-Sim engineering contract

These rules are binding for every change. If a change needs to break one, update
this file in the same PR and explain why.

## Layout

```
backend/   uv + Python 3.12+ + FastAPI   (app/{schemas,engine,brain,api}, tests/)
frontend/  Next.js 15 App Router + TypeScript + Tailwind v4   (src/{app,components,hooks,lib})
docs/      ROADMAP.md
```

Commands: `cd backend && uv run pytest` · `uv run uvicorn app.main:app --reload` ·
`cd frontend && npm run build` · `npm run dev`.

## 1. Async-only I/O

- All I/O in the backend is async: `httpx.AsyncClient`, `google-genai`'s `client.aio`, and `asyncio`.
  No `requests`, no blocking `time.sleep`, and no sync SDK calls inside the event loop.
- The tick (`WorldEngine.step`) is **synchronous, pure CPU, and never awaits**. Anything slow
  (LLM calls) is started with `asyncio.create_task` by the gatekeeper. Its results are collected
  by `gatekeeper.drain()` on a later tick.
- Background tasks must be tracked and cancelled on shutdown (see `CognitiveGatekeeper.aclose`).

## 2. Strict Pydantic v2 at every boundary

- Every model that crosses a boundary (HTTP body or response, SSE payload, LLM output, or
  cognition context) inherits `extra="forbid"`. New schemas go in `app/schemas/world.py` and are
  mirrored in `frontend/src/lib/types.ts` in the same change.
- **LLMs only return `AgentDecision`**: `action`, `dialogue`, `social_post`, `trust_delta`.
  - Never accept coordinates, tile targets, prices, wallet amounts, or inventory changes from a model.
  - The engine maps `action` → goal tile → A* path. It also owns all money math.
  - Gemini gets the field-identical wire twin `AgentDecisionWire` as `response_schema` (the
    Developer API rejects the `additionalProperties` key that `extra="forbid"` emits). Every reply
    is then re-validated against the strict `AgentDecision`. A validation failure counts as an error
    and falls back to the mock brain. `test_wire_model_mirrors_strict_contract` keeps the twins in sync.
  - Never assume an SDK accepts a schema: assert on the serialized request offline
    (see `test_gemini_wire_schema_is_accepted_by_developer_api`). Fake-client tests can't catch payload errors.
- Prompts are built from the `Situation` model only. Never interpolate raw engine objects or IDs.

## 3. Zero-waste LLM rule

- **No LLM calls inside the fast simulation loop.** The loop may only *request* cognition through
  `CognitiveGatekeeper.try_encounter()` / `.submit()`.
- Cognition triggers are limited to:
  1. a proximity encounter whose pair is off its **30 s** cooldown (and both agents are off the
     per-agent cooldown), with one decision per encounter (the speaker's);
  2. a market **betrayal** (victim → defector), with its own per-grievance cooldown;
  3. a God Mode shock, with at most 3 reactors on the smart model;
  4. a newly formed trade boycott: exactly **one** news bulletin (the Herald editor, fast model).
     Added in Phase 3 so the town paper can announce the coalition. Boycotts are bounded by
     `BOYCOTT_HOURS` plus `BOYCOTT_COOLDOWN_HOURS` per merchant, so this can't become a loop.
- The silent warm-up pre-roll must never reach cognition (`WorldEngine._warming` guards it).
- Failures must be visible: the HUD error chip shows `llm_errors` and the redacted `last_error`.
  Never log or stream unredacted exception text that could contain a key.
- Hard limits: `LLM_CALL_BUDGET` (lifetime calls per process) and `LLM_MAX_INFLIGHT`. When either
  is hit, the request is served by the mock brain. Never queue requests for later.
- Every live call updates the meter (`llm_calls_count`, tokens, `estimated_cost_usd`). The meter
  is shown in the HUD at all times, survives world resets, and must never be hidden.
- `BRAIN_MODE=mock` must keep working with no network and no key. CI runs in mock mode only.

## 4. Determinism

- All randomness in the engine goes through `WorldEngine.rng` (seeded by `SIM_SEED`).
  Never use the module-level `random` or Python's salted `hash()` for decisions. Use `zlib.crc32`.
- The mock brain is a pure function: the same `Situation` gives the same `AgentDecision`.
- Time travel (`engine/history.py`) checkpoints **both** RNG streams with the world, so a fork replays
  exactly. A restore resets the gatekeeper's wall-clock cooldowns, which belong to the old timeline.
  Store immutable log entries by reference. Deep-copy anything the tick mutates.
- Wall-clock is used only for cognition cooldowns and call latency, through an injectable `clock`. Tests inject a
  fake clock, so two engines with the same seed produce identical worlds (see
  `test_same_seed_same_world`). Live runs are not bit-reproducible.

## 5. Neuro-symbolic layer

- **BDI is the decision-maker.** `engine/bdi.py` stays pure (no engine or IO imports beyond schemas).
  The engine executes plan steps. Cognition only adds `OVERRIDE_BONUS` to one option's utility.
  It never sets an intention, and it can never override sleep or pull an agent off shift for leisure.
- **Bargaining is the only way bread changes hands with a merchant.** Payoff constants live in
  `engine/game_theory.py` and are covered by `test_payoff_matrix_matches_spec`. Change them only with
  a 6-day headless run reporting the fair/betrayal/deadlock split.
- `choose_move` always consumes exactly two draws from `WorldEngine.trade_rng`, so branch changes
  don't shift the stream.
- Trust and rumors live in `AgentState.bdi.beliefs`, the single source of truth. `engine/network.py`
  only *reads* them (it stays pure, like `bdi.py`).
- Boycott rules (`boycott_verdict`, threshold −0.18, quorum 3, 24 h) and `RUMOR_TRUST_PENALTY` (−0.12 per
  new believer of a negative rumor) live in `game_theory.py`. A boycotted merchant is skipped in bargaining
  and gets no commission share. Change these only with a 6-day calibration run per shock.
- Scenario-only levers stay inert by default: the cartel defect floor applies only at greed ≥ `CARTEL_GREED`
  (no resident starts there), and `WorldEngine.cartel` is `None` unless the Bread Cartel scenario sets it.
  Both are checkpointed with the world.

## 6. Economy invariants

- Pricing law: `price = base_price * demand / max(supply, 1)` (`economy.compute_price`), eased by
  `PRICE_EASING` and clamped to `[0.25×, 25×]` base. Change constants only with a calibration run
  (a 6-day headless sim per shock) noted in the PR.
- Money only moves through `Economy` methods (`buy`, `pay_wage_tick`, `take_merchant_commission`,
  `grant` for sandbox stimulus/fines, shocks). The treasury may run a deficit. That is intentional.
- The base tax (`WorldEngine.base_tax`, sandbox-tunable 0–50%) is what `_refresh_shocks` restores
  when no TAX_HIKE is active. Never hard-code the default back in.
- Gazette headlines (`Headline`) are deterministic templates fired by engine events (boycott start,
  bread ≥ +80% with hysteresis, rumor reach = 5). They never call an LLM.

## 7. Frontend

- The stream hook owns world state. Components are presentational.
- The canvas renders in `requestAnimationFrame` from refs, so it does not re-render React per frame.
  The static map is pre-baked to an offscreen canvas.
- Two themes driven by `data-theme` on `<html>` and CSS tokens in `globals.css`: **Deep Obsidian**
  (dark) and **Crisp Porcelain** (light). Tokens: `bg-surface`, `text-ink`, `ring-line`, `bg-accent`,
  `text-accent-ink`, `text-on-accent`, `bg-good` / `bg-bad` / `bg-gold` / `bg-cobalt`, `font-display`, …
  Use the tokens or `dark:` variants and never hard-code one theme's colors.
  `bg-accent` is a *fill*. Orange *text* must use `text-accent-ink` (light `#EA580C` is only 3.6:1 on white).
  Every text-on-fill pair must reach 4.5:1 (check, don't eyeball).
  The canvas has its own `PALETTES[theme]`, and the backdrop branches per theme.
- Pointer-reactive visuals write CSS variables from a rAF-throttled listener (see `Backdrop.tsx`), never React state.
- Endpoint polling goes through `usePolling` (only while the tab or popover is open). Time-travel state
  lives in `useTimeTravel`. While previewing the past, every panel shows the checkpoint, but the LLM meter stays live.
- Particle effects go through `useWorldStream().effects` (a ref queue), never React state.
- Animations use transform/opacity only and must be listed in the `prefers-reduced-motion` block.
- Charts use one series per chart (no dual axes) and the per-theme `SERIES` in `EconomyChart.tsx`
  (validated: dark on `#14110f`, light on `#ffffff`, all checks PASS). The trust graph uses the
  diverging `TRUST_COLOR` in `lib/theme.ts` (CVD ΔE ≥ 10), and betrayal edges are also dashed.
  Each chart has a hover tooltip and a table view. Scrubber markers are shape-coded, not color-only.
- X-Ray and scenarios are read-through: `/agents/{id}/xray` never mutates the engine
  (`test_xray_is_read_only`). Scenario choreography lives in `useScenario`, and the backend only does the setup.

## 8. Testing

- Every engine or economy change ships with a pytest. Required suites: A* (determinism,
  optimality, obstacles), economy math, BDI deliberation, game-theory payoffs and strategy,
  mock-brain structured output, gatekeeper gating/metering/telemetry (use a fake Gemini, never the real API),
  Gemini wire-schema and thinking-config serialization, engine determinism and warm-up, time-travel
  restore/fork determinism, boycott verdict and lifecycle, network analytics, and the API contract.
- `make_engine(clock)` cold-starts for speed. Pass `warmup=True` to test the production pre-roll.
- `npm run build` must pass (it type-checks).
- README numbers come from `experiments/run_benchmark.py`. Re-run it and update the table whenever
  engine or economy behavior changes.
