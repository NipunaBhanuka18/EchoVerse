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
- [x] pytest suite and a clean `npm run build`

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
- [x] Gemini `response_schema` fix: strict `extra="forbid"` emitted `additionalProperties`, which the
      Developer API rejects (400). Now a field-identical wire twin plus strict re-validation, with offline regression tests
- [ ] Live Gemini soak test (1 h, budget 300) with a cost report checked into `docs/`
- [ ] Prompt-cache the static system prompt and persona block to cut input tokens

## Phase 2: Neuro-Symbolic Minds, Shocks & Inflation Analytics ✅

**BDI architecture** (`engine/bdi.py`)
- [x] `Beliefs`: perceived bread price (accurate only at the Market), trust scores, known cheats, active rumors
- [x] `Desires`: survival / wealth / reputation utilities from body, wallet, greed, inflation and grievances
- [x] `Intentions`: committed multi-step plans (`walk_market → trade → eat`, `walk_work → work`, …)
- [x] Reconsideration rules: completion, urgent survival pre-emption, hour boundary, cognition nudge
- [x] Utility deliberation replaces the fixed priority chain. Cognition adds a bounded bonus, never a command
- [x] Per-resident greed (temperament default plus overrides, e.g. Cyrus 0.85, Nell 0.10)
- [x] Emergent moods: panicked, suspicious, greedy, happy, content, starving, exhausted, broke
- [x] BDI stack exposed in the API and visualised in the Agent Inspector

**Repeated game-theory bargaining** (`engine/game_theory.py`)
- [x] Prisoner's Dilemma payoff matrix: fair +0.08 · betrayal +35% surplus / −0.25 victim trust · deadlock −0.15
- [x] Tit-for-Tat with forgiveness, tilted by greed, urgency (hunger / scarcity) and trust; dedicated seeded RNG stream
- [x] Trust-based merchant selection; known cheats penalised and forgotten after 2 game days
- [x] Betrayal → `known_hoarders` + gated cognition (accusation dialogue and public call-out post)
- [x] `TradeEvent` log, per-tick particle `Effect`s, and trade analytics (fair-trade rate, betrayals)

**Shocks & economy**
- [x] Shocks: `DROUGHT`, `GOLD_RUSH`, `TAX_HIKE`, `STIMULUS`, `CUSTOM_RUMOR`, with expiry and HUD countdown
- [x] Shock reactions routed to cognition (≤3 reactors: journalist plus most-affected)
- [x] Day-1 smoothing: silent one-day deterministic warm-up (no cognition, $0), realistic wake-up hunger,
      stalls open for the breakfast rush. Day-1 bread stays within ~±35% of base (was −50% by the first evening)
- [x] Slower price easing (fewer intraday spikes); merchants trade whenever they're at the Market
- [x] Economy tab: bread vs base, GDP (already populated on Day 1), money supply, Gini, treasury, fair-trade rate, betrayals

**Studio UI (light & dark)**
- [x] Theme system: Midnight Neon (`#090A14`, glass, neon accents) and Sunlit Paper (`#F8F7F4`, white cards,
      colored shadows), persisted to `localStorage`, no flash on load, animated Sun/Moon toggle
- [x] Animated abstract backdrop (mesh blobs and geometric SVG), GPU-only, honours `prefers-reduced-motion`
- [x] Canvas: swaying wheat, sparkling crystal veins, striped stalls, fountain ripples, pitched roofs with night-glowing windows
- [x] Micro-animations: walking bob and squash, pulsing selection aura, particle bursts (`+coins`, `🍞 −35`, 🤝, ⚡ sparks),
      spring-in floating comic bubbles
- [x] Town Pulse live stream: chat threads with role avatars, mood pills and trust/betrayal badges, trade cards
      with COOP/DEFECT chips, filter pills, Gemini "thinking…" indicator, spring entrances
- [x] HUD error chip for failing LLM calls (redacted last error), so a broken live mode can't hide behind the mock fallback
- [x] Bottom dock padding clears the Next.js dev indicator

**Backlog (carried forward)**
- [ ] CPI basket and an inflation-rate series (hour-over-hour and day-over-day)
- [ ] Per-role income and wealth distribution chart. Gini time series
- [ ] Rumors with economic payloads (e.g. "bread shortage" → panic buying multiplier)
- [ ] Price-responsive demand (substitution and rationing when bread exceeds 3× base)
- [ ] Shock composer: magnitude and duration sliders, scheduled shocks
- [ ] Policy levers: price ceilings, bread subsidies, treasury-funded public works
- [ ] Breakfast-rush price spikes (~2× at 10:00 on some days): staggered wake times or merchant inventory buffers

## Phase 3: Persistent Memory & Replay Scrubbing ⏳

- [ ] Append-only event log (SQLite via `aiosqlite`): ticks, decisions, shocks, posts
- [ ] Deterministic replay: seed plus logged cognition outputs rebuild any tick exactly
- [ ] Timeline scrubber in the UI (jump to any game hour, play forward or back)
- [ ] Long-term memory: nightly summarisation of episodic memories (mock template / LLM within budget)
- [ ] Relationship graph view (trust network, rumor spread paths)
- [ ] Save/load named worlds. Export a run as JSON
- [ ] Multi-client spectating with shared God Mode permissions
