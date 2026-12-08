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
  3. a God Mode shock, with at most 3 reactors on the smart model.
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
- Wall-clock is used only for cognition cooldowns, through an injectable `clock`. Tests inject a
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
- Trust and rumors live in `AgentState.bdi.beliefs`, the single source of truth.

## 6. Economy invariants

- Pricing law: `price = base_price * demand / max(supply, 1)` (`economy.compute_price`), eased by
  `PRICE_EASING` and clamped to `[0.25×, 25×]` base. Change constants only with a calibration run
  (a 6-day headless sim per shock) noted in the PR.
- Money only moves through `Economy` methods (`buy`, `pay_wage_tick`, `take_merchant_commission`,
  shocks). The treasury may run a deficit. That is intentional.

## 7. Frontend

- The stream hook owns world state. Components are presentational.
- The canvas renders in `requestAnimationFrame` from refs, so it does not re-render React per frame.
  The static map is pre-baked to an offscreen canvas.
- Two themes driven by `data-theme` on `<html>` and CSS tokens in `globals.css` (`bg-surface`,
  `text-ink`, `ring-line`, …). Use the tokens or `dark:` variants and never hard-code one theme's colors.
  The canvas has its own `PALETTES[theme]`.
- Particle effects go through `useWorldStream().effects` (a ref queue), never React state.
- Animations use transform/opacity only and must be listed in the `prefers-reduced-motion` block.
- Charts use one series per chart (no dual axes) and the per-theme `SERIES` in `EconomyChart.tsx`
  (validated: dark on `#12142a`, light on `#ffffff`; light orange has a contrast WARN, covered by
  the value label and table view). Each chart has a hover tooltip and a table view.

## 8. Testing

- Every engine or economy change ships with a pytest. Required suites: A* (determinism,
  optimality, obstacles), economy math, BDI deliberation, game-theory payoffs and strategy,
  mock-brain structured output, gatekeeper gating/metering (use a fake Gemini, never the real API),
  Gemini wire-schema serialization, engine determinism and warm-up, and the API contract.
- `make_engine(clock)` cold-starts for speed. Pass `warmup=True` to test the production pre-roll.
- `npm run build` must pass (it type-checks).
