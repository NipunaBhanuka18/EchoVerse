# EchoVerse-Sim Roadmap

Legend: `[x]` done · `[ ]` open

## Phase 0: Foundation & Deterministic Town ✅

- [x] Monorepo layout (`backend/` uv + FastAPI, `frontend/` Next.js 15), MIT license
- [x] `README.md`, `CLAUDE.md` engineering contract, this roadmap
- [x] Strict Pydantic v2 schemas (`extra="forbid"`) for agents, market, posts, bubbles, shocks, snapshots, deltas
- [x] 24×16 tile grid with Farm / Mine / Market / TownSquare / Residential zones, water, trees, rocks, roads
- [x] Weighted, deterministic pure-Python A* (road 1.0 < residential 1.1 < zone 1.2 < grass 1.4)
- [x] 16 residents across 5 roles with temperaments, traits, bios, wallets, homes, work tiles and shift schedules
- [x] Needs model: hunger and energy decay, eating from pocket, sleeping restores energy
- [x] Daily routine planner: sleep → shop-if-hungry → rest-if-exhausted → intent override → work → leisure
- [x] Economy: supply/demand pricing law, easing and clamps, price-indexed wages, tax, treasury, merchant commission
- [x] Supply elasticity, bread spoilage, ore exports, trailing-24h GDP, money supply, Gini
- [x] Async 150 ms tick loop with speed control (0.25×–8×), pause/resume/reset
- [x] SSE stream: snapshot on connect, compact per-tick deltas, slow-client resync
- [x] Dashboard: HUD, interpolated canvas, click-to-inspect, day/night tint, right-panel tabs
- [x] pytest suite (84 tests) and a clean `npm run build`

## Phase 1: Cognitive Gatekeeper & Gossip Propagation ✅

- [x] `AgentDecision` contract: intents only, never coordinates or money
- [x] Encounter detection (radius 1.15 tiles) with a 30 s per-pair and 8 s per-agent cooldown
- [x] One decision per encounter (the more talkative resident speaks). The listener reacts deterministically
- [x] Mock brain: personality × situation templates, CRC32 selection, $0
- [x] Gemini brain: `google-genai` async, `response_schema=AgentDecision`, re-validation, thinking disabled
- [x] Fast/smart model routing (flash-lite for encounters, flash for shocks)
- [x] Hard call budget, in-flight cap, failure fallback to mock, token and cost metering in the HUD
- [x] Trust graph updates from `trust_delta` (speaker full, listener half)
- [x] Bounded episodic memories per agent (12) surfaced in the inspector
- [x] Rumors: seeded by whisper, spread via `spread_rumor` intents, gated by listener trust, reach counter
- [x] Town Pulse feed with post kinds (chatter / complaint / rumor / news / system) and de-duplication
- [ ] Live Gemini soak test (1 h, budget 300) with a cost report checked into `docs/`
- [ ] Prompt-cache the static system prompt and persona block to cut input tokens

## Phase 2: God Mode Shocks & Inflation Analytics 🟡

- [x] Shocks: `DROUGHT`, `GOLD_RUSH`, `TAX_HIKE`, `STIMULUS`, `CUSTOM_RUMOR`, with expiry and HUD countdown
- [x] Shock reactions routed to cognition (≤3 reactors: journalist plus most-affected)
- [x] Economy tab: bread price vs base, GDP, money supply, Gini, treasury, table view
- [ ] CPI basket and an inflation-rate series (hour-over-hour and day-over-day)
- [ ] Per-role income and wealth distribution chart. Gini time series
- [ ] Rumors with economic payloads (e.g. "bread shortage" → panic buying multiplier)
- [ ] Day-1 warm-up transient: bread opens ~6c and dips to ~2c before settling near base by day 3
      (pocket bread delays shopping while farms produce). Pre-warm the market or seed `recent_orders`
- [ ] Price-responsive demand (substitution and rationing when bread exceeds 3× base)
- [ ] Shock composer: magnitude and duration sliders, scheduled shocks
- [ ] Policy levers: price ceilings, bread subsidies, treasury-funded public works

## Phase 3: Persistent Memory & Replay Scrubbing ⏳

- [ ] Append-only event log (SQLite via `aiosqlite`): ticks, decisions, shocks, posts
- [ ] Deterministic replay: seed plus logged cognition outputs rebuild any tick exactly
- [ ] Timeline scrubber in the UI (jump to any game hour, play forward or back)
- [ ] Long-term memory: nightly summarisation of episodic memories (mock template / LLM within budget)
- [ ] Relationship graph view (trust network, rumor spread paths)
- [ ] Save/load named worlds. Export a run as JSON
- [ ] Multi-client spectating with shared God Mode permissions
