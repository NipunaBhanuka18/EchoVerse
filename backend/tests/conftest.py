from __future__ import annotations

import pytest

from app.brain.gatekeeper import CognitiveGatekeeper
from app.config import Settings
from app.engine.simulation import WorldEngine


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def settings() -> Settings:
    return Settings(brain_mode="mock", gemini_api_key=None, _env_file=None)  # type: ignore[call-arg]


def make_engine(clock: FakeClock, seed: int = 42, *, warmup: bool = False) -> WorldEngine:
    """Cold-start engines keep unit tests fast; pass warmup=True for the production pre-roll."""
    gk = CognitiveGatekeeper(Settings(brain_mode="mock", _env_file=None), clock=clock)  # type: ignore[call-arg]
    return WorldEngine(gk, seed=seed, warmup_ticks=1440 if warmup else 0)


def run(engine: WorldEngine, clock: FakeClock, ticks: int) -> None:
    for _ in range(ticks):
        clock.t += 0.15
        engine.step()
