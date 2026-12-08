"""Typed contracts for every boundary of the system.

Rule: every model forbids unknown fields. The LLM may only ever produce an
`AgentDecision` (intent + words). Coordinates, wallets and prices are owned by
the deterministic engine and are never accepted from a model.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ── Enumerations ──────────────────────────────────────────────────────────────
class AgentRole(StrEnum):
    FARMER = "farmer"
    MINER = "miner"
    MERCHANT = "merchant"
    GUARD = "guard"
    JOURNALIST = "journalist"


class ResourceType(StrEnum):
    BREAD = "bread"
    ORE = "ore"


class Temperament(StrEnum):
    CHEERFUL = "cheerful"
    GRUMPY = "grumpy"
    ANXIOUS = "anxious"
    AMBITIOUS = "ambitious"
    GOSSIPY = "gossipy"
    STOIC = "stoic"


class Activity(StrEnum):
    IDLE = "idle"
    WALKING = "walking"
    WORKING = "working"
    EATING = "eating"
    SHOPPING = "shopping"
    SLEEPING = "sleeping"
    TALKING = "talking"


class ZoneName(StrEnum):
    FARM = "Farm"
    MINE = "Mine"
    MARKET = "Market"
    TOWN_SQUARE = "TownSquare"
    RESIDENTIAL = "Residential"


class ShockType(StrEnum):
    DROUGHT = "DROUGHT"
    GOLD_RUSH = "GOLD_RUSH"
    TAX_HIKE = "TAX_HIKE"
    STIMULUS = "STIMULUS"
    CUSTOM_RUMOR = "CUSTOM_RUMOR"


class DecisionAction(StrEnum):
    """The closed set of intents an LLM may express. The engine maps each to a
    deterministic goal; it never receives raw coordinates."""

    WORK = "work"
    BUY_FOOD = "buy_food"
    REST = "rest"
    SOCIALIZE = "socialize"
    SPREAD_RUMOR = "spread_rumor"
    COMPLAIN = "complain"
    IDLE = "idle"


# ── LLM output contract ───────────────────────────────────────────────────────
class AgentDecision(Strict):
    """The ONLY shape cognition may return (Gemini `response_schema`)."""

    action: DecisionAction = Field(description="High-level intent for the next game hour.")
    dialogue: str = Field(max_length=160, description="One short line spoken aloud, in character.")
    social_post: str | None = Field(
        default=None, max_length=240, description="Optional post for the town feed, or null."
    )
    trust_delta: float = Field(
        ge=-1.0, le=1.0, description="Change in trust toward the other party (-1..1)."
    )


# ── Agents ────────────────────────────────────────────────────────────────────
class Personality(Strict):
    temperament: Temperament
    traits: list[str] = Field(max_length=4)
    bio: str


class AgentState(Strict):
    id: str
    name: str
    role: AgentRole
    personality: Personality
    x: float
    y: float
    home: tuple[int, int]
    work: tuple[int, int]
    hunger: float = Field(ge=0, le=100)
    energy: float = Field(ge=0, le=100)
    wallet: float
    inventory: dict[ResourceType, int]
    activity: Activity = Activity.IDLE
    mood: str = "content"
    memories: list[str] = Field(default_factory=list)
    trust: dict[str, float] = Field(default_factory=dict)
    known_rumors: list[str] = Field(default_factory=list)


class AgentFrame(Strict):
    """Lightweight per-tick agent projection for the SSE stream."""

    id: str
    x: float
    y: float
    activity: Activity
    hunger: float
    energy: float
    wallet: float
    mood: str


# ── Economy ───────────────────────────────────────────────────────────────────
class MarketPoint(Strict):
    tick: int
    day: int
    hour: int
    bread_price: float
    ore_price: float
    gdp: float
    money_supply: float
    gini: float


class MarketState(Strict):
    base_prices: dict[ResourceType, float]
    prices: dict[ResourceType, float]
    supply: dict[ResourceType, float]
    demand: dict[ResourceType, float]
    tax_rate: float
    treasury: float
    gdp_24h: float
    unmet_demand: dict[ResourceType, float]


# ── Social layer ──────────────────────────────────────────────────────────────
class SocialPost(Strict):
    id: int
    tick: int
    day: int
    hour: int
    minute: int
    author_id: str
    author_name: str
    author_role: AgentRole | None
    content: str
    kind: Literal["chatter", "complaint", "rumor", "news", "system"]
    source: Literal["mock", "gemini", "engine"]


class SpeechBubble(Strict):
    agent_id: str
    text: str
    expires_tick: int


class Rumor(Strict):
    id: str
    text: str
    origin_id: str
    created_tick: int
    reach: int = 1


# ── God Mode ──────────────────────────────────────────────────────────────────
class GodModeEvent(Strict):
    type: ShockType
    magnitude: float | None = Field(default=None, gt=0, le=1000)
    message: str | None = Field(default=None, min_length=3, max_length=200)
    target_agent_id: str | None = None

    @model_validator(mode="after")
    def _rumor_needs_text(self) -> GodModeEvent:
        if self.type is ShockType.CUSTOM_RUMOR and not self.message:
            raise ValueError("CUSTOM_RUMOR requires a `message`")
        return self


class ActiveShock(Strict):
    type: ShockType
    label: str
    started_tick: int
    expires_tick: int | None


class ControlCommand(Strict):
    action: Literal["pause", "resume", "reset", "speed"]
    speed: float | None = Field(default=None, ge=0.25, le=8.0)

    @model_validator(mode="after")
    def _speed_needs_value(self) -> ControlCommand:
        if self.action == "speed" and self.speed is None:
            raise ValueError("`speed` action requires a `speed` value")
        return self


# ── Map ───────────────────────────────────────────────────────────────────────
class ZoneRect(Strict):
    name: ZoneName
    x: int
    y: int
    w: int
    h: int


class TownMap(Strict):
    width: int
    height: int
    tiles: list[str] = Field(description="Row-major terrain codes, one string per row.")
    legend: dict[str, str]
    zones: list[ZoneRect]
    homes: list[tuple[int, int]]


# ── Cognition telemetry ───────────────────────────────────────────────────────
class CognitionMeter(Strict):
    brain_mode: Literal["mock", "gemini"]
    effective_mode: Literal["mock", "gemini"]
    fallback_reason: str | None = None
    model_fast: str
    model_smart: str
    llm_calls_count: int = 0
    llm_errors: int = 0
    mock_decisions_count: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    call_budget: int
    calls_remaining: int
    inflight: int = 0
    gated_by_cooldown: int = 0
    gated_by_budget: int = 0


# ── World stream ──────────────────────────────────────────────────────────────
class Clock(Strict):
    tick: int
    day: int
    hour: int
    minute: int


class WorldSnapshot(Strict):
    clock: Clock
    paused: bool
    speed: float
    agents: list[AgentState]
    market: MarketState
    history: list[MarketPoint]
    posts: list[SocialPost]
    bubbles: list[SpeechBubble]
    rumors: list[Rumor]
    active_shocks: list[ActiveShock]
    cognition: CognitionMeter


class WorldDelta(Strict):
    clock: Clock
    paused: bool
    speed: float
    agents: list[AgentFrame]
    market: MarketState
    new_points: list[MarketPoint]
    new_posts: list[SocialPost]
    bubbles: list[SpeechBubble]
    active_shocks: list[ActiveShock]
    cognition: CognitionMeter
