"""HTTP + SSE surface. Every request/response body is a strict Pydantic model."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sse_starlette.sse import EventSourceResponse

from app.engine.simulation import WorldEngine
from app.schemas.world import (
    ActiveShock,
    AgentState,
    ControlCommand,
    GodModeEvent,
    ShockType,
    TownMap,
    WorldSnapshot,
)

router = APIRouter()


class Health(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    brain_mode: str
    tick: int
    subscribers: int


class GodModeAck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accepted: bool
    shock: ActiveShock


class ControlAck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paused: bool
    speed: float
    tick: int


def get_engine(request: Request) -> WorldEngine:
    return request.app.state.engine


@router.get("/health", response_model=Health)
async def health(engine: WorldEngine = Depends(get_engine)) -> Health:
    return Health(
        status="ok",
        brain_mode=engine.gatekeeper.meter().effective_mode,
        tick=engine.tick,
        subscribers=len(engine._subscribers),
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
