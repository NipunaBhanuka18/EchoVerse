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
- [x] Gemini brain: `google-genai` async, `response_schema=AgentDecision`, re-validation, minimal thinking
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

## Phase 3: Time Travel, Trade Coalitions & Editorial UI ✅

**Live Gemini fix**
- [x] `gemini-2.5-flash-lite` returns 404 for new users. Both tiers now default to `gemini-3.5-flash-lite`
      (`gemini-3.5-flash`'s free tier is only 20 requests/day). Cost is priced per model, not per tier
- [x] Gemini 3.x rejects `thinking_budget=0` (400 INVALID_ARGUMENT). The brain sends `thinking_level="minimal"`, asserted
      offline against the SDK's serialized request body (`test_gemini3_request_uses_thinking_level_not_budget`)
- [x] Cost defaults updated to Gemini 3.5 list prices (override with `PRICE_*`)

**Time-travel snapshot history & replay** (`engine/history.py`)
- [x] Hourly checkpoints (agents, runtimes, economy, both RNG streams, logs, rumors, shocks, boycotts) in a 240-hour ring buffer
- [x] Immutable logs shared by reference. Capture costs ~1–3 ms and ~155 KB per game hour
- [x] `GET /api/v1/history`, `GET /api/v1/history/{tick}` (read-only past view), `POST /api/v1/replay/{tick}` (fork)
- [x] Forking discards the abandoned future (checkpoints and markers) and records a `fork` marker
- [x] Timeline markers for shocks, betrayals, boycotts and forks
- [x] Tests: hourly capture, ring bound, exact restore, fork determinism, no aliasing, warm-up isolation

**Emergent trade boycotts** (`engine/game_theory.py`)
- [x] Pure `boycott_verdict`: quorum ≥3 villagers with an opinion, mean trust < −0.18 (tuned from ≥4 / −0.45)
- [x] 24-game-hour boycott: no bargaining with the merchant, no commission share, ⛔ badge on the canvas
- [x] Exactly one cognition call per boycott (the Herald's news bulletin, a new `boycott` trigger), plus a 24 h grace period
- [x] Phase 3 is trajectory-neutral: with no boycott, a 3-day drought run hashes identically to Phase 2
- [x] Damaging rumors carry a trust payload: subject by name match, deterministic negative-keyword check,
      −0.12 trust per new believer
- [x] Calibrated with 6-day runs per shock: boycotts emerge on Day 1 under drought or a whispered rumor, none in a
      quiet baseline (trade split unchanged), bread recovers to base in every run

**Gossip cascade & trust-network analytics** (`engine/network.py`)
- [x] `RumorHop` provenance (who told whom, when) recorded on every spread
- [x] `GET /api/v1/network` (`?tick=` for history): nodes, directed trust edges, betrayal flags, rumor paths,
      polarization index `4·w⁺·w⁻·mean|t|`, density, warm/cold tie counts

**Editorial UI: Obsidian & Espresso / Warm Alabaster**
- [x] New token system: obsidian `#0B0A09`, espresso `#161311` / `#1F1A17`, umber borders `#2E2722`, crisp white `#F7F5F0`,
      terracotta `#D97742`. Alabaster `#F6F3EE` with white cards, warm shadows and espresso ink `#181512`. Serif display type, film grain
- [x] Interactive backdrop: topographic contours (dark) and Bauhaus paper-cut shapes (light), pointer parallax via CSS vars,
      swelling with world tension (shocks, boycotts, live thinking)
- [x] Canvas palettes harmonized to both themes. Boycott badges and warning rings. Frozen historical frames
- [x] Time-Travel scrubber: bread sparkline, shape-coded markers, keyboard slider, hover tooltip, Back to Live / Resume From Here
- [x] Network tab (`TrustGraph.tsx`): circular trust graph, green trust and dashed red distrust/betrayal edges, animated
      rumor pulses, hover focus, layer toggles, stat tiles, table view, gossip cascades
- [x] Neural Telemetry popover: per-call trigger, latency, tokens, cost, BDI nudge and errors
- [x] Chart and trust colors re-validated with the dataviz validator on both new surfaces (all checks PASS)

**Demo-readiness polish**
- [x] **X-Ray: A\* & BDI** canvas mode: live route as a dashed vector path, A\* explored tiles revealed in expansion
      order, frontier tiles, goal reticle, plus BDI plan and option-utility readout (`/agents/{id}/xray`, read-only, tested)
- [x] **Guided scenarios** (`Scenarios ▾`): *The Bread Cartel & Boycott* (market cornering, cartel defect floor ≥75% at
      greed ≥0.95, three-gossip rumor; 12/12 seeded runs boycott within 27 game hours) and *Drought Shock & Time-Travel
      Fork* (surge, guided rewind, fork, stimulus)
- [x] Telemetry **cost-savings** metric: engine ticks ($0) vs. gated cognition vs. naive every-tick LLM, as % cost saved
- [x] Geometric SVG favicon (`app/icon.svg`): no more `/favicon.ico` 404
- [x] End-to-end browser drive of both scenarios in mock mode: no console errors, no 4xx/5xx responses

## Phase 3.5: Spectator Storytelling, Sandbox & Reproducible Science ✅

**Vivid high-contrast palettes**
- [x] Dark "Deep Obsidian & Vivid Amber/Gold": `#070709` shell, `#14110F` cards, `#3D2E24` borders, `#FAF8F5` ink,
      tangerine `#FF7A2F`, emerald `#10B981`, coral `#F43F5E`, gold `#FBBF24`
- [x] Light "Crisp Porcelain & Bold Editorial Pop": white cards on `#F7F4EF`, ink `#11100E`, burnt-orange `#EA580C`
      fill (orange *text* uses `#C2410C` for 5.2:1), emerald, cobalt `#2563EB`, rose `#E11D48`
- [x] Every text/fill pair ≥ 4.5:1. Chart and trust palettes re-validated (all PASS). The literal emerald/rose trust
      pair fails deutan separation (ΔE 5.6), so the trust graph uses `#10B981`/`#E11D48` (dark) and `#0D9488`/`#E11D48` (light)
- [x] Canvas: golden wheat, glowing sapphire/amethyst crystals, coral-and-cream stalls, turquoise water and square,
      white-ringed tokens with drop shadows

**Direction 1: living storytelling & spectator controls**
- [x] **The EchoVerse Gazette** (`Headline`, `new_headlines` in the stream): boycott start, bread ≥ +80% (re-arms below
      +50%), rumor reaching 5 believers. Deterministic templates, checkpointed, warm-up-silent, tested
- [x] **Follow mode**: eased 1.75× camera clamped to the map, spotlight vignette and pulsing ring, camera-aware hit-testing,
      Prev/Next resident, Esc to release
- [x] **Sandbox Tuning**: `POST /api/v1/sandbox` (strict) for base tax 0–50% (now persistent: shocks override, then
      restore it), base bread price, and stimulus/fine via `Economy.grant` (money-conserving, wallet floor at 0)

**Direction 2: reproducible multi-seed benchmark**
- [x] `backend/experiments/run_benchmark.py`: seeds 42/101/202/303/404 × Baseline/Drought/Stimulus/Gold Rush × 6 days,
      mean ± std for bread inflation, Gini, avg trust, betrayal rate and boycotts. Results embedded in the README,
      raw runs in `experiments/results.json`. Determinism guarded by `tests/test_benchmark.py`

## Phase 4: Scientific Rigor, Replay Proof & Cognitive Ablation ✅

**Bit-for-bit deterministic replay** (`tests/test_deterministic_replay.py`)
- [x] Hour 24 checkpoint → Hour 48 → restore → replay: RNG streams, coordinates, wallets, beliefs, trust matrices,
      intentions, runtime paths, market and logs are identical (SHA-256), plus a counterfactual-divergence test
- [x] A stress test exposed **24/30 diverging replays** (restore reset cognition cooldowns, dropped pending mock
      decisions, mid-tick capture, float knife-edge at 30 s = 200 × 0.15 s). Fixed: end-of-tick capture, checkpointed
      cooldown ages (rebased on restore) and pending decisions, µs-quantized elapsed time → 30/30 identical

**State invariants** (`tests/test_invariants.py`)
- [x] Money conservation `Σ wallets + treasury − exports = const`. Found and fixed a commission leak
      (−12.44 coins / 6 days when no merchant was on duty) and a sandbox rounding asymmetry
- [x] Bounds (hunger, energy, trust, wallets ≥ 0, supply, price clamp), and the PD inequalities T > R > P > S, 2R > T + S

**Experiments** (`backend/experiments/`)
- [x] 30-seed paired benchmark: levels + Δ vs Baseline with 95% t-CIs. Temporal shock dynamics (peak, time-to-peak,
      recovery), Gini exposure, mean belief error, intention completion
- [x] Cognitive ablation (15 seeds × A pure utility / B BDI / C BDI+GT / D full hybrid): food deprivation,
      trade success, community trust, intention completion, deliberation load
- [x] `Ablation` switches and write-only `EngineStats` instrumentation (default = full model, trajectory-identical)

**Explainability & docs**
- [x] `GET /api/v1/agents/{id}/trace`: beliefs, belief error, desires, scored candidate plans (nudge-flagged),
      intention, reconsideration reason and recent decisions. `GET /api/v1/metrics`: R_avoid, fallback rate,
      nudge/completion rates and more
- [x] `docs/TECHNICAL_REPORT.md`: invariants, payoff inequalities, gatekeeper metrics, protocol, assumptions, limitations

## Phase 4.5: Visitor Sandbox, Isolated Sessions & Mobile ✅

**Per-session isolated worlds** (`backend/app/sessions.py`, `tests/test_sessions.py`)
- [x] `X-Session-Id` header / `?session_id=` stream param → one `WorldEngine` per visitor (`"default"` when absent,
      malformed ids → 400). The frontend keeps a per-tab id in `sessionStorage`
- [x] New worlds are ~10 ms deep copies of one pre-warmed template (bit-identical to a cold start) instead of a
      1.3 s blocking warm-up; `reset()` restores the pristine copy
- [x] Worlds tick only while watched; max 25 (LRU, unwatched first); 10-minute idle expiry; evicted streams get
      `close` and reconnect
- [x] `CognitionLedger`: Gemini client, `LLM_CALL_BUDGET`, `LLM_MAX_INFLIGHT` and the meter shared by every session

**Visitor onboarding** (`POST /api/v1/residents/spawn`, `WelcomeModal.tsx`)
- [x] Name (sanitized, ≤20 chars, blank → town name, duplicates numbered) + role; home in the Residential zone,
      balanced traits, 60c treasury-granted purse, intention deliberated immediately
- [x] At most 4 visitors per world (oldest recycled, founders never); the estate returns via
      `Economy.absorb_estate`, all references dropped; money conservation holds; no RNG draws
- [x] 1.2 s logo reveal, Follow camera on the newcomer, `/health` wake-up ping while typing, sessionStorage-gated

**Resident nudges** (`POST /api/v1/residents/{id}/nudge`)
- [x] `market`: `NUDGE_BONUS` (+1.0) on *eat* via a pure `bdi.Context` flag, immediate re-deliberation, never during
      sleep, clears after one trade; `rumor`: nearest awake resident within 4 tiles via the existing cascade, with a
      bounded, name-free gossip pool; `stimulus`: +50c clamped to the treasury
- [x] Half-game-hour cooldown per resident and action (429); counted as `visitor_nudge`, never as cognition
- [x] "Your Resident's Story" toasts, nudge pill bar in the Inspector, 1-click PNG town snapshot

**Mobile app layout** (`MobileShell.tsx`, `useIsMobile.ts`)
- [x] < 768 px: zero-scroll `h-dvh` shell, one-row HUD with the always-visible LLM meter and a `⋯` drawer, map in the
      top 46 %, Follow / X-Ray thumb pills, 4-tab workspace that jumps to the Inspector on any resident tap
- [x] Touch-sized canvas hit radius, DPR re-read on resize, bubbles scaled for small maps; desktop tree unchanged

**Polish**
- [x] Economy and Network tabs rebuilt on shared `Panel` / `Kpi` cards (semantic accents, tabular numerals)
- [x] Gazette **Inspect** selects + follows the story's resident; **Dismiss** closes it (desktop and mobile)

## Phase 5: Persistent Memory ⏳

- [ ] Append-only event log (SQLite via `aiosqlite`): ticks, decisions, shocks, posts
- [ ] Persist the checkpoint timeline across restarts. Replay logged cognition outputs exactly
- [ ] Long-term memory: nightly summarisation of episodic memories (mock template / LLM within budget)
- [ ] Save/load named worlds. Export a run as JSON
- [ ] Shareable worlds: invite others into your session (read-only spectators or shared God Mode)
