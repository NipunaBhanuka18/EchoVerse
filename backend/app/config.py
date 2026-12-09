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
    gemini_model_fast: str = "gemini-3.5-flash-lite"
    # Shock reactions also default to flash-lite: gemini-3.5-flash's free tier is only 20 requests/day.
    gemini_model_smart: str = "gemini-3.5-flash-lite"

    # USD per 1M tokens (input, output), Gemini 3.5 paid-tier list prices as of 2026-12.
    # "fast" prices apply to calls on `gemini_model_fast`, "smart" prices to any other model
    # (so a smart tier that routes to flash-lite is billed at flash-lite prices).
    # Override via env if Google changes pricing.
    price_fast_in: float = 0.30
    price_fast_out: float = 2.50
    price_smart_in: float = 1.50
    price_smart_out: float = 9.00

    llm_call_budget: int = Field(default=300, ge=0)
    llm_max_inflight: int = Field(default=3, ge=1)
    llm_timeout_s: float = Field(default=12.0, gt=0)
    encounter_cooldown_s: float = Field(default=30.0, ge=0)

    tick_interval_ms: int = Field(default=150, ge=20)
    warmup_ticks: int = Field(default=1440, ge=0, description="Silent pre-roll before Day 1 06:00.")
    sim_seed: int = 42
    cors_origins: list[str] = ["http://localhost:3000"]


    def price_for(self, model: str) -> tuple[float, float]:
        if model == self.gemini_model_fast:
            return self.price_fast_in, self.price_fast_out
        return self.price_smart_in, self.price_smart_out


@lru_cache
def get_settings() -> Settings:
    return Settings()
