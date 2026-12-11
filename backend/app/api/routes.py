"""HTTP + SSE surface. Every request/response body is a strict Pydantic model."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from sse_starlette.sse import EventSourceResponse

from app.engine.residents import MAX_VISITORS
from app.engine.simulation import WorldEngine
from app.sessions import DEFAULT_SESSION
from app.schemas.world import (
    ActiveShock,
    AgentState,
    BDITrace,
    ControlCommand,
    GodModeEvent,
    NudgeAck,
    NudgeRequest,
    HistoryTimeline,
    ReplayAck,
    SandboxAck,
    SandboxCommand,
    ScenarioAck,
    ScientificMetrics,
    ShockType,
    SpawnAck,
    SpawnRequest,
    TelemetryReport,
    TownMap,
    TrustNetwork,
    WorldSnapshot,
    XRayView,
)

router = APIRouter()


class Health(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    brain_mode: str
    tick: int
    subscribers: int
    sessions: int


class GodModeAck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accepted: bool
    shock: ActiveShock


class ControlAck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paused: bool
    speed: float
    tick: int


async def get_engine(
    request: Request,
    x_session_id: str | None = Header(default=None, description="This visitor's isolated world."),
    session_id: str | None = Query(default=None, description="Same as X-Session-Id (for EventSource)."),
) -> WorldEngine:
    """Each visitor session has its own world; no id means the shared "default" world."""
    try:
        return await request.app.state.sessions.get(x_session_id or session_id or DEFAULT_SESSION)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/health", response_model=Health)
async def health(request: Request, engine: WorldEngine = Depends(get_engine)) -> Health:
    """Also creates the caller's world, so the welcome screen's wake-up ping pre-builds it."""
    return Health(
        status="ok",
        brain_mode=engine.gatekeeper.meter().effective_mode,
        tick=engine.tick,
        subscribers=len(engine._subscribers),
        sessions=len(request.app.state.sessions),
    )


@router.get("/api/v1/map", response_model=TownMap)
async def town_map(engine: WorldEngine = Depends(get_engine)) -> TownMap:
    return engine.grid.to_schema()


@router.get("/api/v1/world", response_model=WorldSnapshot)
async def world(engine: WorldEngine = Depends(get_engine)) -> WorldSnapshot:
    return engine.snapshot()


@router.get("/api/v1/agents/{agent_id}", response_model=AgentState)
async def agent(agent_id: str, engine: WorldEngine = Depends(get_engine)) -> AgentState:
    a = engine.agents.get(agent_id)
    if a is None:
        raise HTTPException(404, f"unknown agent {agent_id!r}")
    return a


@router.get("/api/v1/stream")
async def stream(request: Request, engine: WorldEngine = Depends(get_engine)) -> EventSourceResponse:
    """`snapshot` once on connect (and after resets), then a `delta` per tick."""
    queue = engine.subscribe()

    async def events() -> AsyncIterator[dict[str, str]]:
        try:
            yield {"event": "snapshot", "data": engine.snapshot().model_dump_json()}
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event, data = await asyncio.wait_for(queue.get(), timeout=5.0)
                except TimeoutError:
                    continue
                if event == "close":  # world evicted/expired: end the stream, the client reconnects
                    break
                yield {"event": event, "data": data}
        finally:
            engine.unsubscribe(queue)

    return EventSourceResponse(events(), ping=10)


@router.post("/api/v1/god-mode", response_model=GodModeAck)
async def god_mode(ev: GodModeEvent, engine: WorldEngine = Depends(get_engine)) -> GodModeAck:
    if ev.type is ShockType.CUSTOM_RUMOR and ev.target_agent_id and ev.target_agent_id not in engine.agents:
        raise HTTPException(404, f"unknown agent {ev.target_agent_id!r}")
    shock = engine.apply_god_mode(ev)
    return GodModeAck(accepted=True, shock=shock)


@router.post("/api/v1/control", response_model=ControlAck)
async def control(cmd: ControlCommand, engine: WorldEngine = Depends(get_engine)) -> ControlAck:
    match cmd.action:
        case "pause":
            engine.paused = True
        case "resume":
            engine.paused = False
        case "speed":
            assert cmd.speed is not None
            engine.speed = cmd.speed
        case "reset":
            engine.reset()
            engine.broadcast_snapshot()
            return ControlAck(paused=engine.paused, speed=engine.speed, tick=engine.tick)
    engine.broadcast_delta()
    return ControlAck(paused=engine.paused, speed=engine.speed, tick=engine.tick)


# ── Phase 3: time travel, network analytics, neural telemetry ────────────────
@router.get("/api/v1/history", response_model=HistoryTimeline)
async def history(engine: WorldEngine = Depends(get_engine)) -> HistoryTimeline:
    """Hourly checkpoints (up to 240) plus event markers for the scrubber."""
    return engine.history_timeline()


@router.get("/api/v1/history/{tick}", response_model=WorldSnapshot)
async def history_at(tick: int, engine: WorldEngine = Depends(get_engine)) -> WorldSnapshot:
    """Inspect the world exactly as it was at a past checkpoint (read-only)."""
    snap = engine.snapshot_at(tick)
    if snap is None:
        raise HTTPException(404, f"no checkpoint at tick {tick}")
    return snap


@router.post("/api/v1/replay/{tick}", response_model=ReplayAck)
async def replay(tick: int, engine: WorldEngine = Depends(get_engine)) -> ReplayAck:
    """Fork reality: restore the checkpoint at `tick`, drop the abandoned future, resume."""
    dropped = engine.restore(tick)
    if dropped is None:
        raise HTTPException(404, f"no checkpoint at tick {tick}")
    engine.broadcast_snapshot()
    return ReplayAck(accepted=True, clock=engine.clock, discarded_frames=dropped)


@router.get("/api/v1/network", response_model=TrustNetwork)
async def trust_network(tick: int | None = None, engine: WorldEngine = Depends(get_engine)) -> TrustNetwork:
    """Live social-graph analytics, or `?tick=` for a past checkpoint."""
    net = engine.network(tick)
    if net is None:
        raise HTTPException(404, f"no checkpoint at tick {tick}")
    return net


@router.get("/api/v1/telemetry", response_model=TelemetryReport)
async def telemetry(engine: WorldEngine = Depends(get_engine)) -> TelemetryReport:
    """Recent live Gemini calls (latency, tokens, trigger, BDI nudge) + the meter."""
    return engine.gatekeeper.telemetry(engine_ticks=engine.lifetime_ticks, agents=len(engine.agents))


@router.get("/api/v1/agents/{agent_id}/xray", response_model=XRayView)
async def xray(agent_id: str, engine: WorldEngine = Depends(get_engine)) -> XRayView:
    """A* route + explored/frontier tiles + BDI utilities for one agent (read-only)."""
    view = engine.xray(agent_id)
    if view is None:
        raise HTTPException(404, f"unknown agent {agent_id!r}")
    return view


@router.post("/api/v1/scenarios/{name}", response_model=ScenarioAck)
async def scenario(name: Literal["bread_cartel", "drought_fork"],
                   engine: WorldEngine = Depends(get_engine)) -> ScenarioAck:
    """Guided showcase: deterministic setup on the live world (the UI choreographs the rest)."""
    ack = engine.run_scenario(name)
    engine.broadcast_delta()
    return ack


@router.post("/api/v1/sandbox", response_model=SandboxAck)
async def sandbox(cmd: SandboxCommand, engine: WorldEngine = Depends(get_engine)) -> SandboxAck:
    """God Mode sandbox: base tax (0–50%), base bread price, stimulus/fine on one resident."""
    if cmd.grant is not None and cmd.grant.agent_id not in engine.agents:
        raise HTTPException(404, f"unknown agent {cmd.grant.agent_id!r}")
    ack = engine.apply_sandbox(cmd)
    engine.broadcast_delta()
    return ack


@router.get("/api/v1/agents/{agent_id}/trace", response_model=BDITrace)
async def bdi_trace(agent_id: str, engine: WorldEngine = Depends(get_engine)) -> BDITrace:
    """Explainable BDI trace: beliefs + belief error, desires, scored candidate plans,
    the committed intention, and why/when the agent last reconsidered."""
    t = engine.trace(agent_id)
    if t is None:
        raise HTTPException(404, f"unknown agent {agent_id!r}")
    return t


@router.get("/api/v1/metrics", response_model=ScientificMetrics)
async def scientific_metrics(engine: WorldEngine = Depends(get_engine)) -> ScientificMetrics:
    """R_avoid, fallback rate, intention-nudge/completion rates, belief error, deprivation, trade success."""
    return engine.metrics()


@router.post("/api/v1/residents/spawn", response_model=SpawnAck)
async def spawn_resident(req: SpawnRequest, engine: WorldEngine = Depends(get_engine)) -> SpawnAck:
    """A visitor moves in as a new resident (home, wallet, traits and BDI owned by the engine).
    At most MAX_VISITORS custom residents live at once: the oldest moves out first."""
    agent, recycled = engine.spawn_visitor(req.name, req.role)
    # Deltas only update residents a client already knows: resync everyone with a snapshot.
    engine.broadcast_snapshot()
    return SpawnAck(accepted=True, agent=agent.model_copy(deep=True), recycled_id=recycled,
                    visitors=len(engine.visitor_ids()), max_visitors=MAX_VISITORS)


@router.post("/api/v1/residents/{agent_id}/nudge", response_model=NudgeAck)
async def nudge_resident(agent_id: str, req: NudgeRequest, engine: WorldEngine = Depends(get_engine)) -> NudgeAck:
    """Visitor micro-interaction: send a resident to market, have them whisper a rumor to
    their nearest neighbour, or give them a 50c treasury stimulus (never overdraws it).
    `applied: false` explains why the resident couldn't (asleep, broke, nobody near)."""
    if agent_id not in engine.agents:
        raise HTTPException(404, f"unknown agent {agent_id!r}")
    wait = engine.nudge_cooldown(agent_id, req.action)
    if wait:
        raise HTTPException(429, f"Give them a moment: try again in {wait} game minutes.")
    ack = engine.nudge(agent_id, req.action)
    engine.broadcast_delta()  # bubbles, coins and rumors show up for everyone right away
    return ack
