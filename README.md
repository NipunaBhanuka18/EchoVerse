# EchoVerse-Sim

*Emergent Multi-Agent Society & Economy Sandbox powered by Deterministic Physics & Event-Triggered LLM Cognition*

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![Pydantic v2](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Sixteen residents of a 24×16 tile town walk to work, earn wages, get hungry,
haggle for bread, cheat each other, hold grudges, gossip, and complain on a
live town feed. You play god: you can trigger a drought, start a gold rush,
raise taxes, hand out stimulus money, or whisper a rumor to one resident and
watch it spread.

The core idea is that **almost nothing here needs an LLM.** Each resident runs
a classical **BDI (Belief–Desire–Intention)** mind. Every market purchase is a
round of a **repeated Prisoner's Dilemma**. Movement, hunger, wages and prices
are plain deterministic Python. The language model is only called at moments
where words matter: two residents meeting, a betrayal at the market, or a God
Mode shock. Every call is gated, budgeted and metered on screen. With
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
                    │                     └─ trust · memories · rumors ◀─intent nudge─ ├─ mock brain        │
                    │                                │                                 └─ Gemini (async)    │
 Browser ◀──SSE──── │  /api/v1/stream ◀── snapshot + per-tick delta (positions, market, chats, trades, FX)  │
                    └─────────────────────────────────────────────────────────────────────────────────────┘
```

| Component | Location | Responsibility |
|---|---|---|
| **World Engine** | `backend/app/engine/simulation.py` | Async 150 ms tick. Needs, BDI execution, movement, work, bargaining, encounters, shocks, rumor spread. Runs a silent one-day **warm-up** so Day 1 opens at steady state |
| **BDI Engine** | `backend/app/engine/bdi.py` | Perceive → appraise → reconsider → deliberate. Utility-scored options and committed plans |
| **Game-Theory Bargaining** | `backend/app/engine/game_theory.py` | Payoff matrix, Tit-for-Tat with forgiveness, deterministic RNG stream |
| **Deterministic Economy** | `backend/app/engine/economy.py` | Pricing law, easing and clamps, supply elasticity, price-indexed wages, tax and treasury, spoilage, ore exports, trailing 24 h GDP, Gini |
| **Town Grid** | `backend/app/engine/map_grid.py` | 24×16 tiles, five named zones, weighted 4-connected A* with deterministic tie-breaking |
| **Cognitive Gatekeeper** | `backend/app/brain/gatekeeper.py` | The only door to an LLM. Per-pair, per-agent and per-grievance cooldowns, in-flight cap, hard call budget, cost metering, "thinking" tracker, redacted error reporting, graceful fallback to mock |
| **Mock Brain** | `backend/app/brain/mock_brain.py` | Personality × situation templates (chatter, gossip, complaints, accusations, shock reactions) selected by CRC32 |
| **Gemini Brain** | `backend/app/brain/gemini_brain.py` | `google-genai` structured output, fast/smart model routing, token accounting |
| **Memory Store** | `AgentState.memories` + `bdi.beliefs` | Bounded episodic memory (12 items), trust graph, known cheats (forgotten after 2 days), rumors. Persistence is planned for Phase 3 |
| **SSE Streamer** | `backend/app/api/routes.py` | `snapshot` on connect or reset, then a compact `delta` each tick carrying new chats, trades and particle effects |
| **Interactive 2D Town Canvas** | `frontend/src/components/TownCanvas.tsx` | Themed vector town: swaying wheat, sparkling crystal veins, striped stalls, fountain ripples, glowing windows at night. Bobbing avatars, selection aura, particle bursts (`+coins`, `🍞 −35`, 🤝, ⚡), spring-in comic bubbles |
| **Studio Dashboard** | `frontend/src/app/page.tsx` | Dark "Midnight Neon" and light "Sunlit Paper" themes (persisted), animated geometric backdrop, glass HUD with LLM meter and error chip, God Mode dock, Town Pulse live chat, BDI Inspector, Economy charts |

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

Toggle **☀ / 🌙** in the HUD to switch between the light and dark studio
themes. Your choice is saved in `localStorage`.

### 3. Live AI (optional)

```bash
# backend/.env
BRAIN_MODE=gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL_FAST=gemini-2.5-flash-lite   # encounters & betrayal accusations
GEMINI_MODEL_SMART=gemini-2.5-flash       # God Mode shock reactions
LLM_CALL_BUDGET=300                       # hard ceiling; beyond it → mock
```

The HUD meter (`Calls: X/300 | Est. Cost: $0.0000`) is computed from the token
usage Gemini reports and the per-model prices in `app/config.py`
(`PRICE_*` env vars override them).
- **Fallback:** if the key is missing, a call fails, or the budget runs out,
  that decision falls back to the mock brain.
- **Errors:** a red **⚠ LLM errors** chip appears in the HUD. Hover it to see
  the last error, with any API key redacted.
- **Thinking indicator:** while a Gemini reply is in flight, Town Pulse shows
  who is "thinking…".

### Tests & build

```bash
cd backend  && uv run pytest        # 119 tests: A*, economy, BDI, game theory, brains, gatekeeper, engine, API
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

## Roadmap

| Phase | Theme | Status |
|---|---|---|
| **0** | Foundation & Deterministic Town: grid, A*, needs, supply/demand economy, SSE, canvas | ✅ Done |
| **1** | Cognitive Gatekeeper & Gossip Propagation: encounter gating, budget meter, mock/Gemini brains, trust, rumors | ✅ Done |
| **2** | Neuro-Symbolic Minds, God Mode Shocks & Inflation Analytics: BDI architecture, repeated-PD bargaining, betrayal cognition, shock library, warm-up, trade analytics, dual-theme studio UI | ✅ Done |
| **3** | Persistent Memory & Replay Scrubbing: SQLite event log, memory summarisation, timeline scrubber, deterministic replay | ⏳ Planned |

The full checklist is in [`docs/ROADMAP.md`](docs/ROADMAP.md). Engineering
rules are in [`CLAUDE.md`](CLAUDE.md).

## License

[MIT](LICENSE)
