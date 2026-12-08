"""FastAPI entrypoint: `uv run uvicorn app.main:app --reload`."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.brain.gatekeeper import CognitiveGatekeeper
from app.config import Settings, get_settings
from app.engine.simulation import WorldEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app(settings: Settings | None = None, *, autostart: bool = True) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        gatekeeper = CognitiveGatekeeper(settings)
        engine = WorldEngine(
            gatekeeper,
            seed=settings.sim_seed,
            tick_interval_ms=settings.tick_interval_ms,
            warmup_ticks=settings.warmup_ticks,
        )
        app.state.engine = engine
        if autostart:
            await engine.start()
        try:
            yield
        finally:
            await engine.stop()
            await gatekeeper.aclose()

    app = FastAPI(
        title="EchoVerse-Sim",
        version="0.1.0",
        summary="Deterministic world engine + event-triggered LLM cognition.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
