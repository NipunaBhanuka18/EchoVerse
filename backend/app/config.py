"""Runtime configuration loaded from environment / `.env` (pydantic-settings)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    brain_mode: Literal["mock", "gemini"] = "mock"
    gemini_api_key: str | None = None
    gemini_model_fast: str = "gemini-2.5-flash-lite"
    gemini_model_smart: str = "gemini-2.5-flash"

    # USD per 1M tokens (input, output). Override if Google changes pricing.
    price_fast_in: float = 0.10
    price_fast_out: float = 0.40
    price_smart_in: float = 0.30
    price_smart_out: float = 2.50

    llm_call_budget: int = Field(default=300, ge=0)
    llm_max_inflight: int = Field(default=3, ge=1)
    llm_timeout_s: float = Field(default=12.0, gt=0)
    encounter_cooldown_s: float = Field(default=30.0, ge=0)

    tick_interval_ms: int = Field(default=150, ge=20)
    warmup_ticks: int = Field(default=1440, ge=0, description="Silent pre-roll before Day 1 06:00.")
    sim_seed: int = 42
    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
