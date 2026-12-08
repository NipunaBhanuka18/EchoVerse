# EchoVerse-Sim

*Emergent Multi-Agent Society & Economy Sandbox powered by Deterministic Physics & Event-Triggered LLM Cognition*

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![Pydantic v2](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Sixteen residents of a 24×16 tile town walk to work, earn wages, get hungry, buy
bread at prices set by supply and demand, gossip, and complain on a town feed.
You play god: you can trigger a drought, start a gold rush, raise taxes, hand out
stimulus money, or whisper a rumor to one resident and watch it spread.

The core idea is that **almost nothing here needs an LLM.** Movement, hunger,
wages and prices are plain deterministic Python. The language model is only
called at moments where words matter (two residents meeting, or a God Mode
shock), and every call is gated, budgeted and metered on screen. With
`BRAIN_MODE=mock` the whole app runs offline at **$0**.

---

## Why a hybrid tick?

| | Naïve "LLM every tick" agents | EchoVerse Hybrid Tick Architecture |
|---|---|---|
| **Movement / pathing** | LLM picks coordinates each step | Pure-Python A* on a weighted grid |
| **Needs (hunger, energy)** | LLM "decides" when it's hungry | Deterministic decay curves + thresholds |
| **Prices** | LLM invents numbers | `price = base × demand / max(supply, 1)` |
| **Wallet math** | LLM-written balances drift | Engine-owned. The LLM can't touch money |
| **When the LLM runs** | 16 agents × 6.7 ticks/s ≈ **107 calls/s** | Only on **encounters** (30 s per-pair cooldown) or **God Mode shocks** |
| **Cost for one hour of play** | Hundreds of dollars | Cents (fast model) and capped by a hard call budget, or **$0** in mock mode |
| **Latency in the loop** | Seconds per tick | **0 ms**: cognition is async and never blocks the 150 ms tick |
| **Reproducibility** | None | Seeded RNG; the mock brain is a pure function of its input |
| **Output safety** | Free-form text parsed with hope | Strict `AgentDecision` schema (`extra="forbid"`), re-validated |

## System architecture

```
                    ┌──────────────────────────── backend (FastAPI, asyncio) ───────────────────────────┐
                    │                                                                                    │
 God Mode ─POST──▶  │  api/routes.py ──▶ WorldEngine (150 ms tick)  ──encounter / shock──▶ Cognitive    │
 Controls ─POST──▶  │                     ├─ MapGrid + A*                                Gatekeeper     │
                    │                     ├─ Economy (supply/demand,                   ├─ cooldowns    │
                    │                     │   wages, tax, GDP, Gini)                   ├─ call budget  │
                    │                     ├─ needs / routines / rumors                 ├─ mock brain   │
                    │                     └─ memories & trust      ◀──AgentDecision── └─ Gemini (async)│
                    │                                │                                                  │
 Browser ◀──SSE──── │  /api/v1/stream  ◀── snapshot + per-tick delta (positions, market, posts, meter)  │
                    └────────────────────────────────────────────────────────────────────────────────────┘
```

| Component | Location | Responsibility |
|---|---|---|
| **World Engine** | `backend/app/engine/simulation.py` | Async 150 ms tick loop. Runs residents' daily routines, needs, movement, work and shopping. Turns cognition *intents* into goals, applies God Mode shocks, spreads rumors |
| **Deterministic Economy** | `backend/app/engine/economy.py` | Pricing law, price easing and clamping, supply elasticity, price-indexed wages, tax and treasury, spoilage, ore exports, trailing 24 h GDP, Gini |
| **Town Grid** | `backend/app/engine/map_grid.py` | 24×16 tiles, five named zones, weighted 4-connected A* with deterministic tie-breaking |
| **Cognitive Gatekeeper** | `backend/app/brain/gatekeeper.py` | The only door to an LLM. Per-pair and per-agent cooldowns, in-flight cap, hard call budget, cost metering, graceful fallback to mock |
| **Mock Brain** | `backend/app/brain/mock_brain.py` | Personality × situation templates selected by CRC32. Zero cost and fully reproducible |
| **Gemini Brain** | `backend/app/brain/gemini_brain.py` | `google-genai` structured output (`response_schema=AgentDecision`), fast/smart model routing, token accounting |
| **Memory Store** | `AgentState.memories / trust / known_rumors` | Bounded per-agent episodic memory (12 items), pairwise trust in [-1, 1], rumor sets. Persistence is planned for Phase 3 |
| **SSE Streamer** | `backend/app/api/routes.py` | `snapshot` on connect or reset, then a compact `delta` each tick. Slow clients are re-synced with a fresh snapshot |
| **Interactive 2D Town Canvas** | `frontend/src/components/TownCanvas.tsx` | HTML5 canvas with a pre-baked static layer, interpolated avatars, role badges, speech bubbles, day/night tint, click-to-inspect |
| **Dashboard** | `frontend/src/app/page.tsx` | HUD (clock, price ticker, brain badge, LLM call/cost meter), God Mode dock, and tabs for Town Pulse feed, Agent Inspector and Economy charts |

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
balances. The engine maps `action` to a goal tile and runs A* itself.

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

### 3. Live AI (optional)

```bash
# backend/.env
BRAIN_MODE=gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL_FAST=gemini-2.5-flash-lite   # routine encounters
GEMINI_MODEL_SMART=gemini-2.5-flash       # God Mode shock reactions
LLM_CALL_BUDGET=300                       # hard ceiling; beyond it → mock
```

The HUD meter (`Calls: X/300 | Est. Cost: $0.0000`) is computed from the token
usage Gemini reports and the per-model prices in `app/config.py`
(`PRICE_*` env vars override them). If the key is missing, a call fails, or the
budget runs out, that decision falls back to the mock brain and the badge shows it.

### Tests & build

```bash
cd backend  && uv run pytest        # A*, economy math, mock brain contract, gatekeeper, engine, API
cd frontend && npm run build        # type-checks and builds the dashboard
```

## API

| Method | Path | Body / notes |
|---|---|---|
| `GET` | `/health` | status, effective brain mode, tick |
| `GET` | `/api/v1/map` | `TownMap`: tiles, zones, homes |
| `GET` | `/api/v1/world` | full `WorldSnapshot` |
| `GET` | `/api/v1/agents/{id}` | full `AgentState` (memories, trust, rumors, inventory) |
| `GET` | `/api/v1/stream` | SSE: `snapshot`, then `delta` per tick |
| `POST` | `/api/v1/god-mode` | `{"type": "DROUGHT" \| "GOLD_RUSH" \| "TAX_HIKE" \| "STIMULUS" \| "CUSTOM_RUMOR", "magnitude"?, "message"?, "target_agent_id"?}` |
| `POST` | `/api/v1/control` | `{"action": "pause" \| "resume" \| "reset" \| "speed", "speed"?: 0.25–8}` |

### God Mode shocks

| Shock | Effect (deterministic) | Duration |
|---|---|---|
| `DROUGHT` | Farm output −50%, bread demand +20% (hoarding) | 2 game days |
| `GOLD_RUSH` | Ore demand ×3, mine output ×1.5, miner wages ×2 | 2 game days |
| `TAX_HIKE` | Wage tax 5% → `magnitude`% (default 25) | 2 game days |
| `STIMULUS` | +`magnitude` coins (default 50) to every wallet. Demand scales with √(money supply) | one-off |
| `CUSTOM_RUMOR` | Seeds a rumor in the target resident (or the Herald editor). It spreads through encounters, gated by trust | until forgotten |

Each shock also triggers at most **3** cognition calls (a journalist plus the
residents most affected), routed to the smart model.

## Roadmap

| Phase | Theme | Status |
|---|---|---|
| **0** | Foundation & Deterministic Town: grid, A*, routines, needs, supply/demand economy, SSE, canvas | ✅ Done |
| **1** | Cognitive Gatekeeper & Gossip Propagation: encounter gating, budget meter, mock/Gemini brains, trust, rumors | ✅ Done |
| **2** | God Mode Shocks & Inflation Analytics: shock library, CPI basket, wage/price spirals, per-role income charts | 🟡 Shocks done, analytics in progress |
| **3** | Persistent Memory & Replay Scrubbing: SQLite event log, memory summarisation, timeline scrubber, deterministic replay | ⏳ Planned |

The full checklist is in [`docs/ROADMAP.md`](docs/ROADMAP.md). Engineering
rules are in [`CLAUDE.md`](CLAUDE.md).

## License

[MIT](LICENSE)
