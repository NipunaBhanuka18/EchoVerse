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


class IntentionGoal(StrEnum):
    EAT = "eat"
    WORK = "work"
    REST = "rest"
    SLEEP = "sleep"
    SOCIALIZE = "socialize"
    GO_HOME = "go_home"


class Move(StrEnum):
    COOPERATE = "COOPERATE"
    DEFECT = "DEFECT"


class TradeOutcome(StrEnum):
    FAIR = "fair"                      # (C, C)
    SELLER_DEFECTED = "seller_defected"  # merchant gouged the buyer
    BUYER_DEFECTED = "buyer_defected"    # buyer short-changed the merchant
    DEADLOCK = "deadlock"              # (D, D) — no trade
    STALL = "stall"                    # no merchant on duty: plain market purchase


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
    greed: float = Field(ge=0, le=1, description="Temptation to defect in trades.")


# ── BDI (Belief–Desire–Intention) ─────────────────────────────────────────────
class Beliefs(Strict):
    """What the agent thinks is true — not necessarily what *is* true."""

    perceived_bread_price: float
    known_hoarders: list[str] = Field(default_factory=list)
    trust_scores: dict[str, float] = Field(default_factory=dict)
    active_rumors: list[str] = Field(default_factory=list)


class Desires(Strict):
    """Weighted utilities in [0, 1]; recomputed every tick from beliefs + body."""

    survival: float = Field(ge=0, le=1)
    wealth: float = Field(ge=0, le=1)
    reputation: float = Field(ge=0, le=1)


class Intention(Strict):
    """A committed multi-step plan. Kept until done, failed, or out-competed."""

    goal: IntentionGoal
    plan: list[str]
    step: int = 0
    status: Literal["active", "done", "failed"] = "active"
    since_tick: int
    utility: float
    reason: str
    source: Literal["deliberation", "cognition"] = "deliberation"


class BDIState(Strict):
    beliefs: Beliefs
    desires: Desires
    intention: Intention | None = None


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
    bdi: BDIState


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
    intention: IntentionGoal | None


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


class Conversation(Strict):
    """A cognition-driven exchange, rendered as a chat thread in Town Pulse."""

    id: int
    tick: int
    day: int
    hour: int
    minute: int
    kind: Literal["encounter", "shock", "betrayal"]
    speaker_id: str
    speaker_name: str
    speaker_role: AgentRole
    speaker_mood: str
    listener_id: str | None = None
    listener_name: str | None = None
    listener_role: AgentRole | None = None
    dialogue: str
    reply: str | None = None
    trust_delta: float
    action: DecisionAction
    source: Literal["mock", "gemini"]


class TradeEvent(Strict):
    """One round of the repeated bargaining game at the Market."""

    id: int
    tick: int
    day: int
    hour: int
    minute: int
    buyer_id: str
    buyer_name: str
    seller_id: str | None
    seller_name: str | None
    buyer_move: Move | None
    seller_move: Move | None
    outcome: TradeOutcome
    qty: int
    unit_price: float
    paid: float
    surplus: float = Field(description="Coins extracted by the defector (0 if none).")
    buyer_trust_delta: float
    seller_trust_delta: float


class Effect(Strict):
    """Ephemeral visual cue for the canvas particle system."""

    kind: Literal["coins", "spend", "hunger", "trade_fair", "betrayal", "deadlock", "rumor"]
    agent_id: str
    label: str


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
    thinking: list[str] = Field(default_factory=list, description="Agents awaiting a live LLM reply.")
    last_error: str | None = Field(default=None, description="Most recent LLM failure (redacted, truncated).")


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
    conversations: list[Conversation]
    trades: list[TradeEvent]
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
    new_conversations: list[Conversation]
    new_trades: list[TradeEvent]
    effects: list[Effect]
    bubbles: list[SpeechBubble]
    rumors: list[Rumor]
    active_shocks: list[ActiveShock]
    cognition: CognitionMeter
