# EchoVerse-Sim

*A deterministic, neuro-symbolic multi-agent social and economic simulation with event-triggered LLM cognition.*

> **Precisely:** the simulation core (movement, needs, BDI minds, bargaining, prices) is deterministic.
> With the mock brain, a run is **bit-for-bit reproducible** from its seed, including replays from any
> checkpoint (proved by test). With live Gemini, cognition is **stochastic** (sampling, network latency,
> wall-clock cooldowns), so live runs are demonstrations. Every number in this README comes from mock mode.
> Details: [`docs/TECHNICAL_REPORT.md`](docs/TECHNICAL_REPORT.md).

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![Pydantic v2](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

![EchoVerse-Sim Interactive Studio UI](docs/Screenshot%202026-12-09%20160504.png)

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

Visitors don't just watch: each browser tab gets **its own isolated town**, can **move in as a new
resident**, and can **nudge** residents to the market, into gossip, or a small stimulus, on desktop
or in a zero-scroll **mobile app layout**. See [Visitor sandbox](#visitor-sandbox-your-own-town).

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
| **Reproducibility** | None | Mock brain: bit-for-bit replay from any checkpoint (`test_deterministic_replay.py`). Live Gemini: stochastic |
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
 God Mode ─POST──▶  │  api/routes.py ─X-Session-Id─▶ SessionManager ─▶ WorldEngine ×N (150 ms tick)       │
 Controls ─POST──▶  │                     ├─ BDI cycle per agent ─────────┐                               │
                    │                     ├─ Repeated PD at the market    │ encounter / betrayal / shock  │
                    │                     ├─ MapGrid + A*                 └──────────▶ Cognitive Gatekeeper │
                    │                     ├─ Economy (supply/demand,                   ├─ cooldowns (world) │
                    │                     │   wages, tax, GDP, Gini)                   ├─ shared LLM ledger │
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
| **Session Manager** | `backend/app/sessions.py` | One isolated `WorldEngine` per visitor session (`X-Session-Id` / `?session_id=`). Worlds are ~10 ms clones of one pre-warmed template, tick only while watched, max **25** (LRU), expire after **10 min** idle. All share one `CognitionLedger` (LLM budget + meter) |
| **World Engine** | `backend/app/engine/simulation.py` | Async 150 ms tick. Needs, BDI execution, movement, work, bargaining, encounters, shocks, rumor spread. Runs a silent one-day **warm-up** so Day 1 opens at steady state |
| **BDI Engine** | `backend/app/engine/bdi.py` | Perceive → appraise → reconsider → deliberate. Utility-scored options and committed plans |
| **Game-Theory Bargaining** | `backend/app/engine/game_theory.py` | Payoff matrix, Tit-for-Tat with forgiveness, deterministic RNG stream, emergent **trade-boycott** verdicts |
| **Time-Travel Timeline** | `backend/app/engine/history.py` | Hourly checkpoints (both RNG streams, agents, economy, logs) in a 240-hour ring buffer. Inspect any past hour, or fork the live world from it |
| **Trust Network Analytics** | `backend/app/engine/network.py` | Directed trust graph (16 nodes, edges −1…+1), betrayal flags, rumor cascade paths, polarization index, density |
| **Deterministic Economy** | `backend/app/engine/economy.py` | Pricing law, easing and clamps, supply elasticity, price-indexed wages, tax and treasury, spoilage, ore exports, trailing 24 h GDP, Gini |
| **Town Grid** | `backend/app/engine/map_grid.py` | 24×16 tiles, five named zones, weighted 4-connected A* with deterministic tie-breaking |
| **Cognitive Gatekeeper** | `backend/app/brain/gatekeeper.py` | The only door to an LLM. Per-pair, per-agent and per-grievance cooldowns (per world), a process-wide `CognitionLedger` (in-flight cap, hard call budget, cost metering shared by every session), per-call telemetry (latency, tokens, trigger, BDI nudge), "thinking" tracker, redacted error reporting, graceful fallback to mock |
| **Mock Brain** | `backend/app/brain/mock_brain.py` | Personality × situation templates (chatter, gossip, complaints, accusations, shock reactions) selected by CRC32 |
| **Gemini Brain** | `backend/app/brain/gemini_brain.py` | `google-genai` structured output on Gemini 3.5 (`thinking_level=minimal`), fast/smart model routing, token accounting |
| **Memory Store** | `AgentState.memories` + `bdi.beliefs` | Bounded episodic memory (12 items), trust graph, known cheats (forgotten after 2 days), rumors with hop-by-hop spread history. In-memory only (disk persistence is Phase 5) |
| **SSE Streamer** | `backend/app/api/routes.py` | `snapshot` on connect or reset, then a compact `delta` each tick carrying new chats, trades and particle effects |
| **Interactive 2D Town Canvas** | `frontend/src/components/TownCanvas.tsx` | Earth-toned vector town: swaying wheat, sparkling ore veins, striped stalls, fountain ripples, glowing windows at night. Bobbing avatars, selection aura, particle bursts, spring-in comic bubbles, **⛔ BOYCOTT** badges over shunned merchants, frozen historical frames while scrubbing |
| **Editorial Dashboard** | `frontend/src/app/page.tsx` | Two themes: **Deep Obsidian** (dark) and **Crisp Porcelain** (light). Interactive topographic / Bauhaus backdrop, HUD with LLM meter, error chip and **Neural Telemetry** popover, **Time-Travel scrubber**, God Mode dock, and four tabs: Town Pulse, BDI Inspector, Economy, **Network** (trust graph), with KPI cards and framed panels |
| **Visitor onboarding** | `frontend/src/components/WelcomeModal.tsx` | "Enter EchoVerse": name + role, 1.2 s logo reveal, camera follows the new resident. Pings `/health` while you type to wake a sleeping host |
| **Mobile App Shell** | `frontend/src/components/MobileShell.tsx` | Below 768 px: a zero-scroll `100dvh` layout with a one-row HUD, the map in the top 46%, thumb pills and a 4-tab workspace. The desktop tree is untouched |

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

## Visitor sandbox: your own town

Everything above is shared by design; who it is shared *with* is not. Each browser tab is its own
**session** with its own world, and a visitor can live in it.

### Per-session isolated worlds (`X-Session-Id` / `?session_id=`)

- The frontend creates a random session id per tab (`sessionStorage`), sends it as `X-Session-Id` on
  every REST call and as `?session_id=` on the SSE stream (EventSource can't send headers). Requests
  without one use the shared `"default"` world. Malformed ids get a 400.
- Each new session gets a **fresh town from the default seed at 1×**: a ~10 ms deep copy of one
  pre-warmed template, bit-identical to a normal cold start (a test checks this), instead of a 1.3 s
  blocking warm-up. **Reset** restores that pristine copy.
- One visitor's speed, pause, residents, God Mode and time travel never touch anyone else's town.
- Memory and CPU stay bounded: a world **only ticks while someone is watching** its stream, at most
  **25** worlds live at once (least-recently-active evicted first, unwatched ones before watched ones),
  and any world idle for **10 minutes** expires. Viewers of a removed world are told to reconnect and
  get a fresh one.
- The **LLM budget is not per session**: `LLM_CALL_BUDGET`, `LLM_MAX_INFLIGHT` and the cost meter
  live in one process-wide `CognitionLedger`, so public traffic can't exceed your API limits.
- Determinism is per world: with the mock brain each world replays bit-for-bit like before. Live
  Gemini stays stochastic.

### Move in: visitor onboarding (`POST /api/v1/residents/spawn`)

On first visit, **Enter EchoVerse** asks for a name and a trade (farmer, miner, merchant, guard,
journalist). The backend sanitizes the name (letters, digits, spaces and `' . -`, at most **20**
characters; blank → a town name; duplicates get a number) and owns everything else: a home in the
Residential zone, a workplace, balanced traits (cheerful, greed 0.4) and a BDI intention chosen
**immediately** for the current hour. After a 1.2 s logo reveal the camera is already following them.
**Skip & spectate** just watches.

- **Money stays closed-system:** the standard **60c** purse is a treasury grant (`Economy.grant`).
- **Cap:** at most **4** visitor residents per world. The oldest moves out first (the 16 founders
  never do). Their whole wallet returns to the treasury through `Economy.absorb_estate`, and every
  reference to them (trust, cheat memories, trade history, boycott) is dropped. So
  `Σ wallets + treasury − exports` stays constant (`test_spawning_and_recycling_conserve_money…`).
- **Prices don't read newcomers as inflation:** each visitor's purse is added to the money-supply
  reference. With no visitors the simulation is exactly the old one.
- Spawning takes no draws from either RNG (placement and vitals come from `zlib.crc32`).

### Resident nudges (`POST /api/v1/residents/{id}/nudge`)

Pills in the Inspector (for your residents, or anyone while following) let you poke the BDI mind
without ever touching an intention directly:

| Action | What the engine does |
|---|---|
| `market` | Adds `NUDGE_BONUS` (**+1.0**) to the *eat* option, beating any waking option, with the full `walk_market → trade → eat` plan even with bread in pocket. BDI still decides, **re-deliberates on the spot**, and the nudge clears after one trade (or 3 game hours). Never during the sleep window ("*name* is asleep until morning.") and only if they can afford bread |
| `rumor` | Whispers to the **nearest awake resident within 4 tiles** through the existing rumor cascade (reach, hops, headlines). With nothing new to say, they pass on one of **6** fixed, harmless town rumors that name nobody, so it can't be used to damage anyone's trust and can't grow without bound |
| `stimulus` | **+50c** from the treasury, **clamped to what the treasury holds** (never overdraws it) |

- **Cooldown:** one applied nudge per resident and action per **half a game hour** (429 otherwise).
  It's counted in game time, so a paused world can't be spammed.
- Nudges are external input like God Mode: no LLM call, no RNG draws, counted as `visitor_nudge` (not
  cognition) in the metrics. The reply carries the updated resident, so the Inspector shows the new
  intention at once.
- **Your Resident's Story:** 4-second toasts at the bottom-left of the map narrate *your* resident's
  trades (bought, sold, gouged, short-changed, no deal), rumors heard or spread, nudge results, and
  moving out.
- **Town Snapshot:** the 📷 button in the HUD downloads the live map as `echoverse-snapshot.png`.

### Mobile app layout (`MobileShell.tsx`)

Below **768 px** the page renders an app-like shell instead of the desktop tree (which is unchanged):

- the page never scrolls (`h-dvh`); only the active tab does;
- a one-row HUD: mark, play/pause, speed pill, the **always-visible LLM meter**, and a `⋯` drawer
  (theme, snapshot, time travel, scenarios, brain status, reset);
- the map in the top **46%** with thumb pills: Follow (top-right) and X-Ray (bottom-right). The
  bottom-left is kept clear for story toasts;
- a 4-tab workspace: **Inspector | Feed | Network | Sandbox**. **Tapping any resident switches to the
  Inspector**, so their spotlight (intention, role, wallet, hunger) and nudge pills are on screen with
  no scrolling;
- finger-sized tap targets on the canvas (~22 px), DPR re-read on resize, and speech bubbles that
  scale down on small maps.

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
deterministic templates at $0. **Inspect →** selects and follows the story's
resident (or opens the Economy tab / gossip graph when it names nobody) and
closes the banner; **Dismiss** closes it.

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

The HUD meter (`Calls: X/300 | Est. Cost: $0.0000`) is process-wide (every visitor session draws on
the same budget). It is computed from the token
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
cd backend  && uv run pytest        # 269 tests incl. the replay proof, state invariants, sessions and visitors
cd backend  && uv run python -m experiments.run_benchmark   # 120 runs: 30 paired seeds × 4 scenarios (~1.5 min, 16 cores)
cd backend  && uv run python -m experiments.run_ablation    # 60 runs: 15 seeds × 4 ablation configs
cd frontend && npm run build        # type-checks and builds the dashboard
```

## API

Every endpoint acts on the caller's world: send `X-Session-Id: <1–64 of A–Z a–z 0–9 _ ->` (or
`?session_id=`); without it you get the shared `"default"` world.

| Method | Path | Body / notes |
|---|---|---|
| `GET` | `/health` | status, effective brain mode, tick, stream subscribers, active `sessions`. Also creates the caller's world (the welcome screen uses it as a wake-up ping) |
| `GET` | `/api/v1/map` | `TownMap`: tiles, zones, homes |
| `GET` | `/api/v1/world` | full `WorldSnapshot` (agents with BDI stacks, chats, trades, history) |
| `GET` | `/api/v1/agents/{id}` | full `AgentState`: `bdi.beliefs / desires / intention`, memories, inventory |
| `GET` | `/api/v1/stream` | SSE: `snapshot`, then a `delta` per tick (`new_conversations`, `new_trades`, `effects`, …). Pass `?session_id=`. The stream ends when its world is evicted; reconnect for a fresh one |
| `POST` | `/api/v1/god-mode` | `{"type": "DROUGHT" \| "GOLD_RUSH" \| "TAX_HIKE" \| "STIMULUS" \| "CUSTOM_RUMOR", "magnitude"?, "message"?, "target_agent_id"?}` |
| `POST` | `/api/v1/control` | `{"action": "pause" \| "resume" \| "reset" \| "speed", "speed"?: 0.25–8}` |
| `GET` | `/api/v1/history` | `HistoryTimeline`: hourly checkpoint frames (≤240) plus event markers (shock / betrayal / boycott / fork) |
| `GET` | `/api/v1/history/{tick}` | read-only `WorldSnapshot` of a past checkpoint (404 if none) |
| `POST` | `/api/v1/replay/{tick}` | fork: restore that checkpoint, drop later checkpoints, resume. Broadcasts a fresh `snapshot` |
| `GET` | `/api/v1/network` | `TrustNetwork`: nodes, directed trust edges, rumor paths, polarization, density. `?tick=` for a past checkpoint |
| `GET` | `/api/v1/telemetry` | `TelemetryReport`: the meter, the last 40 live LLM calls, and the cost comparison vs. a naive every-tick loop |
| `POST` | `/api/v1/sandbox` | `{"tax_rate"?: 0–0.5, "bread_base_price"?: 1–20, "grant"?: {"agent_id", "amount": ±500}}`: live policy levers |
| `GET` | `/api/v1/agents/{id}/trace` | `BDITrace`: beliefs and belief error, desires, every candidate plan with its utility (nudges flagged), the committed intention, why/when it last reconsidered, recent intention switches |
| `GET` | `/api/v1/metrics` | `ScientificMetrics`: R_avoid, fallback rate (live), intention-nudge and completion rates, mean belief error, food deprivation, trade success |
| `GET` | `/api/v1/agents/{id}/xray` | `XRayView`: live A\* route, explored and frontier tiles, path cost, intention, BDI option utilities |
| `POST` | `/api/v1/residents/spawn` | `{"name": str ≤64 (sanitized to ≤20), "role": "farmer" \| "miner" \| "merchant" \| "guard" \| "journalist"}` → `SpawnAck`: the new `agent`, `recycled_id` (oldest visitor moved out at the cap of 4), `visitors`, `max_visitors`. Clients get a fresh `snapshot` |
| `POST` | `/api/v1/residents/{id}/nudge` | `{"action": "market" \| "rumor" \| "stimulus"}` → `NudgeAck`: `applied`, a human `message`, `target_id` (rumor), `amount` (stimulus), `wallet`, `treasury`, and the updated `agent`. 404 unknown resident, 429 during the half-game-hour cooldown |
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

All numbers come from two reproducible experiment scripts in
[`backend/experiments/`](backend/experiments/). They are deterministic
(`BRAIN_MODE=mock`, $0), and the raw per-run data is committed
(`results.json`, `ablation_results.json`). Metric definitions, protocol and
caveats are in the [technical report](docs/TECHNICAL_REPORT.md) §5.

**Baseline assumptions.**
- **Population:** 16 residents (4 farmers, 4 miners, 3 merchants, 3 guards,
  2 journalists).
- **Market:** base bread 4c, ore 6c; base tax 5%; treasury 500c.
- **Run:** one silent warm-up day, then 6 game days (8,640 ticks). A shock,
  if any, hits at t = 0.
- **Cognition:** gated mock cognition (deterministic templates). No
  live LLM is involved in any number below.

### 30-seed paired shock benchmark

Each of 30 seeds runs under all four scenarios, so shock effects are **paired
differences** against the same seed's Baseline, with 95% Student-t CIs.

**Levels** (mean ± SD across seeds)

| Scenario | Bread Inflation (%) | Peak Bread (c) | Time-to-Peak (h) | Recovery (h) | Gini Exposure | Avg Trust | Betrayal Rate (%) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 7.2 ± 4.5 | 11.62 ± 2.54 | 41.0 ± 12.0 | 6.1 ± 0.8 | 0.196 ± 0.016 | 0.137 ± 0.018 | 16.5 ± 4.9 |
| Drought | 81.2 ± 13.0 | 73.21 ± 15.87 | 50.4 ± 6.1 | 17.9 ± 14.4 | 0.327 ± 0.026 | 0.119 ± 0.020 | 20.3 ± 5.0 |
| Stimulus | 13.3 ± 4.8 | 11.17 ± 2.45 | 44.4 ± 18.9 | 6.5 ± 0.6 | 0.124 ± 0.008 | 0.140 ± 0.015 | 16.3 ± 5.2 |
| Gold Rush | 12.7 ± 3.2 | 11.70 ± 2.13 | 44.2 ± 11.3 | 6.4 ± 0.8 | 0.290 ± 0.010 | 0.138 ± 0.019 | 16.7 ± 5.6 |

| Scenario | Boycotts | Belief Error (c) | Intention Completion (%) |
|---|---:|---:|---:|
| Baseline | 0.00 ± 0.00 | 0.358 ± 0.064 | 88.0 ± 2.1 |
| Drought | 0.00 ± 0.00 | 1.229 ± 0.186 | 85.1 ± 2.0 |
| Stimulus | 0.00 ± 0.00 | 0.334 ± 0.051 | 88.1 ± 1.1 |
| Gold Rush | 0.00 ± 0.00 | 0.342 ± 0.047 | 87.8 ± 1.8 |

**Paired effects** Δ = shock − Baseline (same seed): mean [95% CI], * = CI excludes 0

| Shock | Δ Bread Inflation (%) | Δ Peak Bread (c) | Δ Recovery (h) | Δ Gini Exposure | Δ Avg Trust | Δ Betrayal Rate (%) | Δ Belief Error (c) | Δ Intention Completion (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Drought | +74.0 [+69.5, +78.5] * | +61.59 [+55.51, +67.68] * | +11.8 [+6.4, +17.1] * | +0.131 [+0.122, +0.139] * | -0.018 [-0.026, -0.011] * | +3.8 [+1.8, +5.9] * | +0.871 [+0.802, +0.940] * | -2.9 [-3.8, -2.1] * |
| Stimulus | +6.1 [+3.8, +8.4] * | -0.45 [-1.41, +0.52] | +0.3 [+0.1, +0.6] * | -0.073 [-0.078, -0.068] * | +0.002 [-0.004, +0.009] | -0.1 [-2.5, +2.2] | -0.024 [-0.047, -0.002] * | +0.1 [-0.7, +0.9] |
| Gold Rush | +5.5 [+3.9, +7.2] * | +0.08 [-0.63, +0.79] | +0.3 [-0.1, +0.7] | +0.093 [+0.087, +0.099] * | +0.001 [-0.006, +0.008] | +0.2 [-1.9, +2.3] | -0.016 [-0.034, +0.002] | -0.2 [-1.1, +0.7] |

*30 paired seeds, 6 game days each after a 1-day warm-up, `BRAIN_MODE=mock`. Reproduce: `cd backend && uv run python -m experiments.run_benchmark`.*

**Reading it.**
- **Drought** is the only large shock:
  - +74 percentage points of mean bread inflation, and a ~18× base
    intraday peak versus ~2.9× in the baseline;
  - ~12 h longer to recover;
  - +0.13 Gini exposure, slightly lower trust, +3.8 pp betrayals;
  - beliefs lag reality (belief error ×3.4);
  - intention completion drops ~3 pp.
- **Stimulus** mildly raises prices (+6 pp) and is the only shock that
  *reduces* inequality (−0.07 Gini exposure).
- **Gold Rush** raises inequality (+0.09), since wealth flows to miners.
- **Boycotts:** none formed naturally in these 120 runs. Buyers route around
  distrusted merchants, so community trust rarely falls far enough. The
  *Bread Cartel* scenario models market cornering to make the mechanism
  observable.

### Cognitive ablation (15 paired seeds)

What each layer of the neuro-symbolic stack contributes. Each row adds one layer:

- **A** Pure utility: no BDI (perfect price information, re-deliberates every
  tick), no bargaining, no cognition.
- **B** BDI only.
- **C** BDI + repeated-PD bargaining.
- **D** Full hybrid: C + gated mock cognition.

Effects are paired against D, the shipped model.

| Configuration | Food Deprivation (%) | Trade Success (%) | Community Trust | Trust Opinions | Intention Completion (%) | Deliberations / agent-h | Belief Error (c) | Cognition Requests |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A: Pure utility | 0.23 ± 0.12 | 100.0 ± 0.0 | 0.000 ± 0.000 | 0 ± 0 | 68.8 ± 1.2 | 59.49 ± 0.01 | 0.000 ± 0.000 | 0 ± 0 |
| B: BDI only | 0.72 ± 0.12 | 100.0 ± 0.0 | 0.000 ± 0.000 | 0 ± 0 | 94.0 ± 0.5 | 1.10 ± 0.02 | 0.201 ± 0.020 | 0 ± 0 |
| C: BDI + Game Theory | 0.82 ± 0.13 | 96.9 ± 1.6 | 0.129 ± 0.043 | 50 ± 4 | 92.8 ± 0.8 | 1.13 ± 0.03 | 0.206 ± 0.022 | 0 ± 0 |
| D: Full hybrid (mock cognition) | 1.87 ± 0.34 | 96.2 ± 4.1 | 0.138 ± 0.017 | 217 ± 5 | 87.8 ± 2.1 | 1.31 ± 0.04 | 0.358 ± 0.071 | 373 ± 11 |

**Paired Δ vs. D (full hybrid)**: mean [95% CI], * = CI excludes 0

| Configuration | Δ Food Deprivation (%) | Δ Trade Success (%) | Δ Community Trust | Δ Intention Completion (%) |
|---|---:|---:|---:|---:|
| A: Pure utility | -1.64 [-1.83, -1.45] * | +3.8 [+1.5, +6.1] * | -0.138 [-0.147, -0.129] * | -19.0 [-20.4, -17.6] * |
| B: BDI only | -1.15 [-1.35, -0.95] * | +3.8 [+1.5, +6.1] * | -0.138 [-0.147, -0.129] * | +6.2 [+5.2, +7.3] * |
| C: BDI + Game Theory | -1.05 [-1.24, -0.87] * | +0.7 [-1.4, +2.8] | -0.009 [-0.029, +0.012] | +5.0 [+3.8, +6.2] * |

*15 paired seeds, 6 game days after a 1-day warm-up, no shock, `BRAIN_MODE=mock`. Reproduce: `cd backend && uv run python -m experiments.run_ablation`.*

**Reading it.**
- **BDI commitment (A → B)** cuts deliberation **54×** (59.5 → 1.1 per
  agent-hour) and raises intention completion from 69% to 94%. Agents stop
  dithering between options.
- **Bargaining (B → C)** is what creates a trust network (0 → 50 opinions,
  mean +0.13), at the cost of ~3% failed trades from deadlocks.
- **Gated cognition (C → D)** quadruples the social graph (217 opinions)
  using only 373 requests per 138,240 agent-ticks: **R_avoid = 99.73%**.
  6.9% of adopted intentions were nudged by cognition.
- **The trade-off is honest:** each layer slightly *raises* food deprivation
  (0.2% → 1.9% of agent-ticks). Commitment delays meals until a plan allows
  them, deadlocks fail purchases, and conversations pause agents. The hybrid
  models richer social behavior; it is not a welfare optimizer.

## Roadmap

| Phase | Theme | Status |
|---|---|---|
| **0** | Foundation & Deterministic Town: grid, A*, needs, supply/demand economy, SSE, canvas | ✅ Done |
| **1** | Cognitive Gatekeeper & Gossip Propagation: encounter gating, budget meter, mock/Gemini brains, trust, rumors | ✅ Done |
| **2** | Neuro-Symbolic Minds, God Mode Shocks & Inflation Analytics: BDI architecture, repeated-PD bargaining, betrayal cognition, shock library, warm-up, trade analytics, dual-theme studio UI | ✅ Done |
| **3** | Time Travel, Coalitions & Editorial UI: hourly checkpoints with scrub & fork, emergent trade boycotts, trust-network analytics, neural telemetry, Gemini 3.5 migration, Obsidian/Alabaster themes | ✅ Done |
| **3.5** | Spectator & Science: The EchoVerse Gazette, Follow mode, Sandbox Tuning, vivid high-contrast palettes, reproducible multi-seed benchmark | ✅ Done |
| **4** | Scientific Rigor: bit-for-bit replay proof, state invariants (money conservation), 30-seed paired benchmark, cognitive ablation, BDI trace API, [technical report](docs/TECHNICAL_REPORT.md) | ✅ Done |
| **4.5** | Visitor Sandbox: per-session isolated worlds with a shared LLM ledger, "Enter EchoVerse" onboarding, resident nudges, story toasts, town snapshot, zero-scroll mobile app layout | ✅ Done |
| **5** | Persistent Memory: SQLite event log, save/load worlds, memory summarisation | ⏳ Planned |

The full checklist is in [`docs/ROADMAP.md`](docs/ROADMAP.md). Engineering
rules are in [`CLAUDE.md`](CLAUDE.md).

## License

[MIT](LICENSE)
