# EchoVerse-Sim

*A deterministic, neuro-symbolic multi-agent social and economic simulation with event-triggered LLM cognition.*

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![Pydantic v2](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Sixteen residents of a 24×16 tile town walk to work, earn wages, get hungry,
haggle for bread, cheat each other, hold grudges, gossip, and complain on a
live town feed. You play god: you can trigger a drought, start a gold rush,
raise taxes, hand out stimulus money, or whisper a rumor to one resident and
watch it spread. Scrub back through ten days of history and fork reality
from any past hour, watch a distrusted merchant get boycotted by the whole
town, and read the social trust graph as it polarizes.

The core idea is that **almost nothing here needs an LLM.** Each resident runs
a classical **BDI (Belief–Desire–Intention)** mind. Every market purchase is a
round of a **repeated Prisoner's Dilemma**. Movement, hunger, wages and prices
are plain deterministic Python. The language model is only called at moments
where words matter: two residents meeting, a betrayal at the market, a God
Mode shock, or the town paper announcing a boycott. Every call is gated, budgeted and metered on screen. With
`BRAIN_MODE=mock` the whole app runs offline at **$0**.

---

## Why a hybrid tick?

| | Naïve "LLM every tick" agents | EchoVerse Neuro-Symbolic Hybrid Tick |
|---|---|---|
| **What to do next** | LLM picks an action each step | BDI deliberation: utility over desires, committed multi-step plans |
| **Trading** | LLM negotiates every sale | Repeated Prisoner's Dilemma, Tit-for-Tat with forgiveness |
| **Movement / pathing** | LLM picks coordinates | Pure-Python A* on a weighted grid |
| **Prices** | LLM invents numbers | `price = base × demand / max(supply, 1)` |
| **Wallet math** | LLM-written balances drift | Engine-owned. The LLM can't touch money |
| **When the LLM runs** | 16 agents × 6.7 ticks/s ≈ **107 calls/s** | Only on **encounters** (30 s per-pair cooldown), **betrayals**, or **God Mode shocks** |
| **Cost for one hour of play** | Hundreds of dollars | Cents (fast model) and capped by a hard call budget, or **$0** in mock mode |
| **Latency in the loop** | Seconds per tick | **0 ms**: cognition is async and never blocks the 150 ms tick |
| **Reproducibility** | None | Seeded RNG streams; the mock brain is a pure function of its input |
| **Output safety** | Free-form text parsed with hope | Strict `AgentDecision` schema (`extra="forbid"`), re-validated |

## Neuro-symbolic minds

### BDI: Belief → Desire → Intention (`backend/app/engine/bdi.py`)

Every tick, each resident who isn't busy runs this cycle:

1. **Perceive.** Update `Beliefs`. The bread price is seen accurately only at
   the Market; elsewhere the belief drifts slowly. Beliefs also hold trust
   scores, known cheats (`known_hoarders`) and active rumors.
2. **Appraise.** Recompute `Desires` in [0, 1]:
   - *survival* from hunger and fatigue
   - *wealth* from greed, poverty and perceived inflation
   - *reputation* from temperament plus grievances to air
3. **Reconsider?** A committed `Intention` is kept unless it finished, an
   urgent survival need pre-empts it, the hour turned, or cognition nudged it.
4. **Deliberate.** Score every option (eat, work, rest, sleep, socialize, go
   home) and commit to the winner's multi-step plan, e.g.
   `walk_market → trade → eat`.

An LLM never sets an intention directly. Its `action` adds a bounded utility
bonus to one option. Gossip can't pull someone off shift, and nothing overrides
sleep.

### Repeated Game-Theory Bargaining (`backend/app/engine/game_theory.py`)

Each market purchase with a merchant on duty is one round between buyer and
seller:

| | seller **COOPERATE** | seller **DEFECT** |
|---|---|---|
| buyer **COOPERATE** | Fair trade, **+0.08** trust both | Merchant gouges **+35%**. Buyer **−0.25** trust and marks them as a cheat |
| buyer **DEFECT** | Buyer stiffs merchant **35%**. Merchant **−0.25** trust and marks them as a cheat | **Deadlock**: no trade, **−0.15** trust both |

- **Strategy:** Tit-for-Tat with forgiveness, tilted by personality greed,
  need urgency (buyer hunger, or market scarcity for the seller) and pairwise
  trust.
- **Partner choice:** buyers pick the merchant they trust most, and known
  cheats are penalised. Reputations therefore emerge from repeated play.
- **Betrayals:** a betrayal is the only market event that reaches the
  Cognitive Gatekeeper (subject to cooldown). The victim produces an angry
  accusation and usually a public call-out post.

## System architecture

```
                    ┌──────────────────────────── backend (FastAPI, asyncio) ────────────────────────────┐
                    │                                                                                     │
 God Mode ─POST──▶  │  api/routes.py ──▶ WorldEngine (150 ms tick)                                        │
 Controls ─POST──▶  │                     ├─ BDI cycle per agent ─────────┐                               │
                    │                     ├─ Repeated PD at the market    │ encounter / betrayal / shock  │
                    │                     ├─ MapGrid + A*                 └──────────▶ Cognitive Gatekeeper │
                    │                     ├─ Economy (supply/demand,                   ├─ cooldowns         │
                    │                     │   wages, tax, GDP, Gini)                   ├─ call budget       │
                    │                     ├─ trust · memories · rumors ◀─intent nudge─ ├─ mock brain        │
                    │                     ├─ boycott coalitions (hourly) ─news──────▶ └─ Gemini (async)    │
                    │                     └─ hourly checkpoint ──▶ Timeline (240 h ring buffer)            │
 Browser ◀──SSE──── │  /api/v1/stream ◀── snapshot + per-tick delta (positions, market, chats, trades, FX)  │
 Scrubber ◀─GET──── │  /api/v1/history · /history/{tick} · POST /replay/{tick} (fork)                       │
 Graph ◀────GET──── │  /api/v1/network (trust graph, rumor paths, polarization) · /api/v1/telemetry        │
                    └─────────────────────────────────────────────────────────────────────────────────────┘
```

| Component | Location | Responsibility |
|---|---|---|
| **World Engine** | `backend/app/engine/simulation.py` | Async 150 ms tick. Needs, BDI execution, movement, work, bargaining, encounters, shocks, rumor spread. Runs a silent one-day **warm-up** so Day 1 opens at steady state |
| **BDI Engine** | `backend/app/engine/bdi.py` | Perceive → appraise → reconsider → deliberate. Utility-scored options and committed plans |
| **Game-Theory Bargaining** | `backend/app/engine/game_theory.py` | Payoff matrix, Tit-for-Tat with forgiveness, deterministic RNG stream, emergent **trade-boycott** verdicts |
| **Time-Travel Timeline** | `backend/app/engine/history.py` | Hourly checkpoints (both RNG streams, agents, economy, logs) in a 240-hour ring buffer. Inspect any past hour, or fork the live world from it |
| **Trust Network Analytics** | `backend/app/engine/network.py` | Directed trust graph (16 nodes, edges −1…+1), betrayal flags, rumor cascade paths, polarization index, density |
| **Deterministic Economy** | `backend/app/engine/economy.py` | Pricing law, easing and clamps, supply elasticity, price-indexed wages, tax and treasury, spoilage, ore exports, trailing 24 h GDP, Gini |
| **Town Grid** | `backend/app/engine/map_grid.py` | 24×16 tiles, five named zones, weighted 4-connected A* with deterministic tie-breaking |
| **Cognitive Gatekeeper** | `backend/app/brain/gatekeeper.py` | The only door to an LLM. Per-pair, per-agent and per-grievance cooldowns, in-flight cap, hard call budget, cost metering, per-call telemetry (latency, tokens, trigger, BDI nudge), "thinking" tracker, redacted error reporting, graceful fallback to mock |
| **Mock Brain** | `backend/app/brain/mock_brain.py` | Personality × situation templates (chatter, gossip, complaints, accusations, shock reactions) selected by CRC32 |
| **Gemini Brain** | `backend/app/brain/gemini_brain.py` | `google-genai` structured output on Gemini 3.5 (`thinking_level=minimal`), fast/smart model routing, token accounting |
| **Memory Store** | `AgentState.memories` + `bdi.beliefs` | Bounded episodic memory (12 items), trust graph, known cheats (forgotten after 2 days), rumors with hop-by-hop spread history. In-memory only (disk persistence is Phase 4) |
| **SSE Streamer** | `backend/app/api/routes.py` | `snapshot` on connect or reset, then a compact `delta` each tick carrying new chats, trades and particle effects |
| **Interactive 2D Town Canvas** | `frontend/src/components/TownCanvas.tsx` | Earth-toned vector town: swaying wheat, sparkling ore veins, striped stalls, fountain ripples, glowing windows at night. Bobbing avatars, selection aura, particle bursts, spring-in comic bubbles, **⛔ BOYCOTT** badges over shunned merchants, frozen historical frames while scrubbing |
| **Editorial Dashboard** | `frontend/src/app/page.tsx` | Two editorial themes: **Obsidian & Espresso** (dark) and **Warm Alabaster** (light). Interactive topographic / Bauhaus backdrop, HUD with LLM meter, error chip and **Neural Telemetry** popover, **Time-Travel scrubber**, God Mode dock, and four tabs: Town Pulse, BDI Inspector, Economy, **Network** (trust graph) |

### The cognition contract

An LLM in EchoVerse can only ever return this object:

```python
class AgentDecision(BaseModel):        # extra="forbid"
    action: DecisionAction             # work | buy_food | rest | socialize | spread_rumor | complain | idle
    dialogue: str                      # ≤160 chars, shown as a speech bubble
    social_post: str | None            # ≤240 chars, posted to Town Pulse
    trust_delta: float                 # [-1, 1], applied to the relationship
```

It never sees internal handles and never returns coordinates, prices or
balances. Gemini receives a field-identical wire twin (`AgentDecisionWire`)
as `response_schema`, because the Developer API rejects the
`additionalProperties` key that `extra="forbid"` emits. Every reply is then
re-validated against the strict model.

## Quickstart

**Prerequisites:** [uv](https://docs.astral.sh/uv/), Node.js 20+.

### 1. Backend

```bash
cd backend
cp .env.example .env          # BRAIN_MODE=mock by default: no key needed, $0
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
cp .env.local.example .env.local   # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev                        # http://localhost:3000
```

Toggle **☀ / 🌙** in the HUD to switch between **Crisp Porcelain** (light:
white cards on warm cream, bold orange / emerald / cobalt / rose pop) and
**Deep Obsidian** (dark: espresso-charcoal cards, vivid tangerine, emerald,
coral and gold). Your choice is saved in `localStorage`. Chart and trust
colors are checked with a colorblind-safety validator, and every text-on-fill
pair meets WCAG AA (4.5:1).

**The EchoVerse Gazette:** a breaking-news banner drops over the map when a
trade boycott begins, bread inflation crosses **+80%** (it re-arms below +50%,
so it can't spam), or a rumor reaches **5** residents. Headlines come from
deterministic templates at $0. **Inspect →** jumps to the merchant, the
Economy tab or the gossip graph.

**Spectator mode:** in the Inspector, **◎ Follow** locks a zoomed camera onto
the resident and spotlights them with a pulsing ring. **◀ Prev / Next ▶**
cycle through the town, and **Esc** releases the camera.

**Sandbox Tuning** (God Mode dock): base tax **0–50%** (a Tax Hike shock still
overrides it while active), base bread price, and an instant **stimulus or
fine** for the selected resident. Every coin moves through the treasury
(`Economy.grant`), fines can't push a wallet below zero, and each change is
posted to the feed and marked ▲ on the timeline.

**Time travel:** drag the scrubber above the God Mode dock to view any of the
last 240 game hours. The whole dashboard (map, feed, charts, trust graph)
shows that moment while the live sim keeps running. Markers show shocks ◆,
betrayals │, boycotts ■ and forks ●. Click **Resume From Here** to restore
that checkpoint and fork a new timeline; the abandoned future is discarded.

**X-Ray: A\* & BDI:** select a resident and toggle the **⌖ X-Ray** chip on the
map. You see the route they're walking as a dashed vector path, the tiles A\*
expanded to plan it (revealed in expansion order), the frontier still queued
when it reached the goal, and a readout of their committed BDI plan with the
live utility of every option. It's classical search and utility scoring,
running for $0 next to the gated LLM (`GET /api/v1/agents/{id}/xray`, read-only).

**Guided scenarios** (`Scenarios ▾` in the HUD). Each one is a 1-click
showcase: the backend does a deterministic setup and the UI walks you through
the rest with a step-by-step toast.

| Scenario | What happens |
|---|---|
| **The Bread Cartel & Boycott** | Cyrus corners the bread market (rivals can't sell while his stall is open), his greed jumps to 0.98 (cartel members DEFECT ≥75% of the time), and a hoarding rumor reaches the town's three gossips. The Network tab shows his reputation sinking until the village declares a Trade Boycott, which breaks the cartel. Across 12 seeds × start days it formed every time: median 11 game hours (~25 s at 4×), max 27 h |
| **Drought Shock & Time-Travel Fork** | A drought at 4× until bread is up 50% (or 12 game hours pass). The toast then rewinds you to the checkpoint just before the drought, you **Resume From Here** to fork reality, and send a **Stimulus** instead |

### 3. Live AI (optional)

```bash
# backend/.env
BRAIN_MODE=gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL_FAST=gemini-3.5-flash-lite   # encounters, betrayal accusations, boycott news
GEMINI_MODEL_SMART=gemini-3.5-flash-lite  # God Mode shock reactions (3.5-flash free tier = 20 req/day)
LLM_CALL_BUDGET=300                       # hard ceiling; beyond it → mock
```

The HUD meter (`Calls: X/300 | Est. Cost: $0.0000`) is computed from the token
usage Gemini reports and the per-model prices in `app/config.py`
(`PRICE_*` env vars override them). "Fast" prices apply to calls on
`GEMINI_MODEL_FAST`, "smart" prices to any other model, so a smart tier routed
to flash-lite is billed at flash-lite prices. Click the pill to open **Neural
Telemetry**:
- the last 40 live calls, with trigger, latency, tokens, cost and the BDI option each one nudged;
- a live **cost-savings** comparison: deterministic engine ticks ($0) vs. gated
  cognition vs. a naive loop that calls an LLM for every agent on every tick,
  as **% cost saved**. The naive baseline is priced at your measured cost per call
  once live calls exist, and before that at a reference 250/70-token call.

> **Gemini 3.x note:** `gemini-2.5-flash-lite` now returns 404 for new users.
> Gemini 3.x also rejects `thinking_budget=0` (400 INVALID_ARGUMENT), so the
> brain sends `thinking_level="minimal"`. A test asserts this offline against
> the SDK's serialized request body.
- **Fallback:** if the key is missing, a call fails, or the budget runs out,
  that decision falls back to the mock brain.
- **Errors:** a red **⚠ LLM errors** chip appears in the HUD. Hover it to see
  the last error, with any API key redacted.
- **Thinking indicator:** while a Gemini reply is in flight, Town Pulse shows
  who is "thinking…".

### Tests & build

```bash
cd backend  && uv run pytest        # 196 tests: A*, economy, BDI, game theory, boycotts, rumors, time travel, network, X-Ray, scenarios, Gazette, sandbox, benchmark, brains, gatekeeper, engine, API
cd backend  && uv run python -m experiments.run_benchmark   # 20 deterministic 6-day runs (~80 s)
cd frontend && npm run build        # type-checks and builds the dashboard
```

## API

| Method | Path | Body / notes |
|---|---|---|
| `GET` | `/health` | status, effective brain mode, tick |
| `GET` | `/api/v1/map` | `TownMap`: tiles, zones, homes |
| `GET` | `/api/v1/world` | full `WorldSnapshot` (agents with BDI stacks, chats, trades, history) |
| `GET` | `/api/v1/agents/{id}` | full `AgentState`: `bdi.beliefs / desires / intention`, memories, inventory |
| `GET` | `/api/v1/stream` | SSE: `snapshot`, then a `delta` per tick (`new_conversations`, `new_trades`, `effects`, …) |
| `POST` | `/api/v1/god-mode` | `{"type": "DROUGHT" \| "GOLD_RUSH" \| "TAX_HIKE" \| "STIMULUS" \| "CUSTOM_RUMOR", "magnitude"?, "message"?, "target_agent_id"?}` |
| `POST` | `/api/v1/control` | `{"action": "pause" \| "resume" \| "reset" \| "speed", "speed"?: 0.25–8}` |
| `GET` | `/api/v1/history` | `HistoryTimeline`: hourly checkpoint frames (≤240) plus event markers (shock / betrayal / boycott / fork) |
| `GET` | `/api/v1/history/{tick}` | read-only `WorldSnapshot` of a past checkpoint (404 if none) |
| `POST` | `/api/v1/replay/{tick}` | fork: restore that checkpoint, drop later checkpoints, resume. Broadcasts a fresh `snapshot` |
| `GET` | `/api/v1/network` | `TrustNetwork`: nodes, directed trust edges, rumor paths, polarization, density. `?tick=` for a past checkpoint |
| `GET` | `/api/v1/telemetry` | `TelemetryReport`: the meter, the last 40 live LLM calls, and the cost comparison vs. a naive every-tick loop |
| `POST` | `/api/v1/sandbox` | `{"tax_rate"?: 0–0.5, "bread_base_price"?: 1–20, "grant"?: {"agent_id", "amount": ±500}}`: live policy levers |
| `GET` | `/api/v1/agents/{id}/xray` | `XRayView`: live A\* route, explored and frontier tiles, path cost, intention, BDI option utilities |
| `POST` | `/api/v1/scenarios/{name}` | `bread_cartel` \| `drought_fork`: deterministic setup for a guided showcase. Returns the steps and the fork checkpoint |

### God Mode shocks

| Shock | Effect (deterministic) | Duration |
|---|---|---|
| `DROUGHT` | Farm output −50%, bread demand +20% (hoarding) | 2 game days |
| `GOLD_RUSH` | Ore demand ×3, mine output ×1.5, miner wages ×2 | 2 game days |
| `TAX_HIKE` | Wage tax 5% → `magnitude`% (default 25) | 2 game days |
| `STIMULUS` | +`magnitude` coins (default 50) to every wallet. Demand scales with √(money supply) | one-off |
| `CUSTOM_RUMOR` | Seeds a rumor in the target resident's beliefs (or the Herald editor's). It spreads through encounters, gated by trust | until forgotten |

Each shock also triggers at most **3** cognition calls (a journalist plus the
residents most affected), routed to the smart model.

### Emergent trade boycotts

Every game hour the villagers (non-merchants) who hold an opinion of a merchant
vote with their trust. If at least **3** of them have an opinion and their
mean trust is below **−0.18**, the town declares a **24-hour Trade Boycott**:
nobody bargains with that merchant (buyers use the plain stall instead) and
the merchant gets no share of market commission. The Herald's editor writes
**one** news bulletin (a single cognition call). After it ends, the merchant
gets 24 hours of grace before a new boycott can form.

**Damaging rumors move trust.** A whispered rumor's subject is the resident
named earliest in it (name match). It counts as negative if it uses words
like *hoard, cheat, gouge, steal, hide, fraud*. Everyone who comes to believe
a negative rumor (the first listener and every later one) trusts its subject
**0.12** less. This is deterministic, with no LLM involved.

Calibration (6-day headless runs, mock brain, production warm-up):

| Run | Boycott | Bread by day (base 4.0) |
|---|---|---|
| baseline | none | 4.6 → 3.2 → 3.1 → 3.4 → 3.7 → 3.3 |
| drought | Cyrus, Day 1 (−0.18, 3 villagers) | 6.9 → 8.4 → 3.8 → 4.5 → 4.0 → 2.9 |
| gold rush / tax hike / stimulus | none | stays ~2.9–4.7 |
| whispered rumor about Cyrus | Cyrus, Day 1 (−0.20, 3 villagers) | 4.7 → 3.1 → 3.4 → 4.1 → 3.9 → 2.8 |

Boycotts emerge under stress or rumor, the market recovers to base afterwards,
and a quiet town stays peaceful (the trade split is unchanged: 76% fair).

## Empirical Simulation Results

A reproducible multi-seed benchmark
([`backend/experiments/run_benchmark.py`](backend/experiments/run_benchmark.py)):
5 seeds × 4 scenarios × 6 game days, deterministic, mock brain, $0. The same
seed and the same code give identical numbers (two separate runs matched to
the last digit), and `tests/test_benchmark.py` guards that.

| Scenario | Bread Inflation (%) | Wealth Gini | Avg Trust | Betrayal Rate (%) | Emergent Boycotts |
|---|---:|---:|---:|---:|---:|
| Baseline | 9.0 ± 6.8 | 0.188 ± 0.029 | 0.141 ± 0.018 | 16.8 ± 5.9 | 0.0 ± 0.0 |
| Drought | 87.5 ± 5.7 | 0.372 ± 0.039 | 0.116 ± 0.030 | 21.7 ± 9.5 | 0.2 ± 0.4 |
| Stimulus | 13.2 ± 5.3 | 0.116 ± 0.007 | 0.138 ± 0.008 | 17.8 ± 2.8 | 0.0 ± 0.0 |
| Gold Rush | 13.7 ± 3.7 | 0.324 ± 0.010 | 0.119 ± 0.014 | 21.4 ± 3.5 | 0.0 ± 0.0 |

*Mean ± sample std over 5 seeds [42, 101, 202, 303, 404], 6 game days each, `BRAIN_MODE=mock`, production warm-up. Reproduce with `cd backend && uv run python -m experiments.run_benchmark`.*

**Metric definitions.** *Bread inflation* is the mean hourly bread price over
the run relative to the base price. *Gini* is wallet inequality at the end of
the run. *Avg trust* is the mean of every directed opinion (−1…+1).
*Betrayal rate* is the share of bargaining rounds where one side defected on
a cooperator (plain stall purchases excluded). *Emergent boycotts* counts
boycotts formed per run.

**Reading it.**
- **Drought** nearly doubles the average bread price (+87.5%) and wealth
  inequality (Gini 0.19 → 0.37). Producers' wages are price-indexed while
  everyone else pays more.
- **Stimulus** leaves prices close to baseline (demand scales with
  √money supply) but makes the town markedly more equal (Gini 0.12).
- **Gold Rush** concentrates wealth in the miners (Gini 0.32).
- **Boycotts** remain rare, stress-driven events: 1 in 5 drought runs, none
  otherwise.

## Roadmap

| Phase | Theme | Status |
|---|---|---|
| **0** | Foundation & Deterministic Town: grid, A*, needs, supply/demand economy, SSE, canvas | ✅ Done |
| **1** | Cognitive Gatekeeper & Gossip Propagation: encounter gating, budget meter, mock/Gemini brains, trust, rumors | ✅ Done |
| **2** | Neuro-Symbolic Minds, God Mode Shocks & Inflation Analytics: BDI architecture, repeated-PD bargaining, betrayal cognition, shock library, warm-up, trade analytics, dual-theme studio UI | ✅ Done |
| **3** | Time Travel, Coalitions & Editorial UI: hourly checkpoints with scrub & fork, emergent trade boycotts, trust-network analytics, neural telemetry, Gemini 3.5 migration, Obsidian/Alabaster themes | ✅ Done |
| **3.5** | Spectator & Science: The EchoVerse Gazette, Follow mode, Sandbox Tuning, vivid high-contrast palettes, reproducible multi-seed benchmark | ✅ Done |
| **4** | Persistent Memory: SQLite event log, save/load worlds, memory summarisation | ⏳ Planned |

The full checklist is in [`docs/ROADMAP.md`](docs/ROADMAP.md). Engineering
rules are in [`CLAUDE.md`](CLAUDE.md).

## License

[MIT](LICENSE)
