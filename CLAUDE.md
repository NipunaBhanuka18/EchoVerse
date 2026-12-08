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
  - Gemini output is passed as `response_schema=AgentDecision` **and** re-validated with
    `AgentDecision.model_validate_json` before use. A validation failure counts as an error
    and falls back to the mock brain.
- Prompts are built from the `Situation` model only. Never interpolate raw engine objects or IDs.

## 3. Zero-waste LLM rule

- **No LLM calls inside the fast simulation loop.** The loop may only *request* cognition through
  `CognitiveGatekeeper.try_encounter()` / `.submit()`.
- Cognition triggers are limited to:
  1. a proximity encounter whose pair is off its **30 s** cooldown (and both agents are off the
     per-agent cooldown), with one decision per encounter (the speaker's);
  2. a God Mode shock, with at most 3 reactors on the smart model.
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

## 5. Economy invariants

- Pricing law: `price = base_price * demand / max(supply, 1)` (`economy.compute_price`), eased by
  `PRICE_EASING` and clamped to `[0.25×, 25×]` base. Change constants only with a calibration run
  (a 6-day headless sim per shock) noted in the PR.
- Money only moves through `Economy` methods (`buy`, `pay_wage_tick`, `take_merchant_commission`,
  shocks). The treasury may run a deficit. That is intentional.

## 6. Frontend

- The stream hook owns world state. Components are presentational.
- The canvas renders in `requestAnimationFrame` from refs, so it does not re-render React per frame.
  The static map is pre-baked to an offscreen canvas.
- Charts use one series per chart (no dual axes) and colors from `SERIES` in `lib/theme.ts`
  (validated for CVD and contrast on the `#151a23` surface). Each chart has a hover tooltip and a
  table view.

## 7. Testing

- Every engine or economy change ships with a pytest. Required suites: A* (determinism,
  optimality, obstacles), economy math, mock-brain structured output, gatekeeper gating/metering
  (use a fake Gemini, never the real API), engine determinism, and the API contract.
- `npm run build` must pass (it type-checks).
