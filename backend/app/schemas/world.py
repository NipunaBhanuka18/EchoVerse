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
    kind: Literal["encounter", "shock", "betrayal", "boycott"]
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

    kind: Literal["coins", "spend", "hunger", "trade_fair", "betrayal", "deadlock", "rumor", "boycott"]
    agent_id: str
    label: str


class SpeechBubble(Strict):
    agent_id: str
    text: str
    expires_tick: int


class RumorHop(Strict):
    """One edge of a gossip cascade: `source` told `target` at `tick`."""

    source: str
    target: str
    tick: int


class Rumor(Strict):
    id: str
    text: str
    origin_id: str
    created_tick: int
    reach: int = 1
    hops: list[RumorHop] = Field(default_factory=list)
    subject_id: str | None = Field(default=None, description="Resident the rumor is about (name match).")
    negative: bool = Field(default=False, description="Damaging rumor: each new holder trusts the subject less.")


class Headline(Strict):
    """A front-page story for "The EchoVerse Gazette" banner (deterministic templates, $0)."""

    id: int
    tick: int
    day: int
    hour: int
    minute: int
    kind: Literal["boycott", "inflation", "rumor"]
    headline: str = Field(max_length=120)
    dek: str = Field(max_length=240, description="The sub-headline.")
    subject_id: str | None = None


class Boycott(Strict):
    """An emergent trade boycott: villagers refuse to bargain with a merchant."""

    merchant_id: str
    merchant_name: str
    started_tick: int
    expires_tick: int
    avg_trust: float = Field(description="Community trust in the merchant when the boycott formed.")
    supporters: int = Field(description="Villagers whose opinion formed the verdict.")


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
    gated_by_inflight: int = 0
    thinking: list[str] = Field(default_factory=list, description="Agents awaiting a live LLM reply.")
    last_error: str | None = Field(default=None, description="Most recent LLM failure (redacted, truncated).")


class LLMCallRecord(Strict):
    """One live Gemini call, for the Neural Telemetry popover."""

    id: int
    tick: int
    day: int
    hour: int
    trigger: Literal["encounter", "shock", "betrayal", "boycott"]
    speaker_id: str
    speaker_name: str
    partner_name: str | None
    model: str
    tier: Literal["fast", "smart"]
    status: Literal["ok", "error"]
    latency_ms: float
    prompt_tokens: int
    output_tokens: int
    cost_usd: float
    action: DecisionAction | None = None
    trust_delta: float | None = None
    nudged_goal: IntentionGoal | None = Field(
        default=None, description="BDI option that receives OVERRIDE_BONUS (None = no nudge)."
    )
    error: str | None = Field(default=None, description="Redacted failure reason.")


class CostComparison(Strict):
    """Gated cognition vs. a naive agent loop that calls an LLM for every agent on every tick."""

    engine_ticks: int = Field(description="Deterministic ticks run this process ($0 each).")
    agents: int
    naive_calls: int = Field(description="engine_ticks × agents.")
    naive_cost_usd: float
    per_call_usd: float
    per_call_basis: Literal["measured", "reference"]
    cognition_requests: int = Field(description="Gated requests (live calls + mock decisions).")
    live_calls: int
    actual_cost_usd: float
    calls_avoided_pct: float
    cost_saved_pct: float


class TelemetryReport(Strict):
    meter: CognitionMeter
    calls: list[LLMCallRecord]
    savings: CostComparison


# ── X-Ray (A* + BDI internals for one agent) ──────────────────────────────────
class XRayView(Strict):
    agent_id: str
    tick: int
    position: tuple[float, float]
    goal: tuple[int, int] | None
    path: list[tuple[int, int]] = Field(description="Remaining A* route the agent is following.")
    explored: list[tuple[int, int]] = Field(description="Tiles A* expanded (in order) to plan that route.")
    frontier: list[tuple[int, int]] = Field(description="Tiles still queued when the goal was reached.")
    path_cost: float
    intention: Intention | None
    utilities: dict[IntentionGoal, float] = Field(description="BDI option utilities right now.")


# ── Sandbox tuning (God Mode) ─────────────────────────────────────────────────
class SandboxGrant(Strict):
    agent_id: str
    amount: float = Field(ge=-500, le=500, description="> 0 stimulus from the treasury, < 0 fine into it.")

    @model_validator(mode="after")
    def _nonzero(self) -> SandboxGrant:
        if self.amount == 0:
            raise ValueError("`amount` must be non-zero")
        return self


class SandboxCommand(Strict):
    tax_rate: float | None = Field(default=None, ge=0.0, le=0.5, description="Base wage tax (0–50%).")
    bread_base_price: float | None = Field(default=None, ge=1.0, le=20.0)
    grant: SandboxGrant | None = None

    @model_validator(mode="after")
    def _something(self) -> SandboxCommand:
        if self.tax_rate is None and self.bread_base_price is None and self.grant is None:
            raise ValueError("set at least one of tax_rate, bread_base_price, grant")
        return self


class SandboxAck(Strict):
    applied: list[str]
    tax_rate: float = Field(description="Effective tax now (a TAX_HIKE shock overrides the base).")
    base_tax_rate: float
    bread_base_price: float
    treasury: float
    wallet: float | None = Field(default=None, description="The granted/fined resident's wallet afterwards.")


# ── Visitor onboarding ("Enter EchoVerse") ───────────────────────────────────
class SpawnRequest(Strict):
    """A visitor moves in. The engine sanitizes the name (≤20 chars; blank → a town name)
    and owns everything else: home, workplace, wallet, traits and BDI state."""

    name: str = Field(default="", max_length=64)
    role: AgentRole


class SpawnAck(Strict):
    accepted: bool
    agent: AgentState
    recycled_id: str | None = Field(default=None, description="Oldest custom resident moved out to stay under the cap.")
    visitors: int = Field(description="Custom residents now active (never more than the cap).")
    max_visitors: int


NudgeAction = Literal["market", "rumor", "stimulus"]


class NudgeRequest(Strict):
    """A visitor nudges one resident. The engine decides whether and how it happens."""

    action: NudgeAction


class NudgeAck(Strict):
    agent_id: str
    action: NudgeAction
    applied: bool = Field(description="False when the resident couldn't act (asleep, broke, nobody near, …).")
    message: str
    target_id: str | None = Field(default=None, description="Who heard the whispered rumor.")
    amount: float = Field(default=0.0, description="Coins moved from the treasury (stimulus).")
    wallet: float
    treasury: float
    agent: AgentState = Field(description="The resident right after the nudge (intention already re-decided).")


# ── Explainability & scientific metrics ──────────────────────────────────────
class DecisionRecord(Strict):
    """One intention switch: when, why, and what won."""

    tick: int
    reason: str
    goal: IntentionGoal
    utility: float
    source: Literal["deliberation", "cognition"]


class PlanCandidate(Strict):
    goal: IntentionGoal
    utility: float
    nudged: bool = Field(description="Utility includes the cognition OVERRIDE_BONUS.")
    plan: list[str]
    selected: bool


class TraceContext(Strict):
    sleep_window: bool
    on_shift: bool
    leisure: bool
    has_bread: bool
    can_shop: bool
    override: DecisionAction | None


class BDITrace(Strict):
    """Explainable decision trace for one resident (GET /agents/{id}/trace)."""

    agent_id: str
    name: str
    tick: int
    beliefs: Beliefs
    actual_bread_price: float
    belief_error: float = Field(description="perceived − actual bread price (coins).")
    belief_error_pct: float
    desires: Desires
    context: TraceContext
    candidates: list[PlanCandidate] = Field(description="Every option scored right now, best first.")
    intention: Intention | None
    reconsider_now: str | None = Field(description="Reason the agent would re-deliberate now (None = committed).")
    last_reconsideration: str | None
    last_reconsideration_tick: int | None
    recent_decisions: list[DecisionRecord]


class ScientificMetrics(Strict):
    """Run-level instrumentation (GET /api/v1/metrics); definitions in docs/TECHNICAL_REPORT.md."""

    tick: int
    agent_ticks: int
    cognition_requests: int
    r_avoid: float | None
    live_calls: int
    fallback_rate: float | None = Field(description="Live mode only: share of wanted LLM calls served by mock.")
    intention_nudge_rate: float | None
    intention_completion_rate: float | None
    mean_belief_error: float | None
    food_deprivation_rate: float | None
    trade_success_rate: float | None
    deliberations: int
    reconsider_reasons: dict[str, int]


# ── Guided scenarios ──────────────────────────────────────────────────────────
class ScenarioAck(Strict):
    name: Literal["bread_cartel", "drought_fork"]
    title: str
    focus_agent_id: str | None = None
    started_tick: int
    fork_tick: int | None = Field(default=None, description="Checkpoint just before the scenario's shock.")
    steps: list[str]


# ── Time travel ───────────────────────────────────────────────────────────────
class HistoryFrame(Strict):
    """Compact summary of one hourly checkpoint (the scrubber's data points)."""

    tick: int
    day: int
    hour: int
    bread_price: float
    gdp: float
    gini: float
    mean_trust: float
    boycotts: int


class TimelineMarker(Strict):
    tick: int
    day: int
    hour: int
    kind: Literal["shock", "betrayal", "boycott", "fork", "sandbox"]
    label: str


class HistoryTimeline(Strict):
    live_tick: int
    capacity: int
    frames: list[HistoryFrame]
    markers: list[TimelineMarker]


class ReplayAck(Strict):
    accepted: bool
    clock: Clock
    discarded_frames: int = Field(description="Checkpoints from the abandoned future that were dropped.")


# ── Social network analytics ──────────────────────────────────────────────────
class NetworkNode(Strict):
    id: str
    name: str
    role: AgentRole
    reputation: float = Field(description="Mean trust others hold in this agent (0 if unknown).")
    trusted_by: int
    distrusted_by: int
    rumors_known: int
    rumors_relayed: int
    boycotted: bool


class NetworkEdge(Strict):
    source: str
    target: str
    trust: float = Field(ge=-1.0, le=1.0)
    betrayal: bool = Field(description="`source` remembers `target` cheating them.")


class RumorPath(Strict):
    rumor_id: str
    text: str
    origin_id: str
    holders: list[str]
    hops: list[RumorHop]


class TrustNetwork(Strict):
    tick: int
    nodes: list[NetworkNode]
    edges: list[NetworkEdge]
    rumor_paths: list[RumorPath]
    mean_trust: float
    polarization: float = Field(ge=0, le=1, description="4·w⁺·w⁻ × mean|trust|: 0 = consensus, 1 = split town.")
    density: float = Field(ge=0, le=1)
    positive_edges: int
    negative_edges: int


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
    boycotts: list[Boycott]
    headlines: list[Headline]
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
    new_headlines: list[Headline]
    effects: list[Effect]
    bubbles: list[SpeechBubble]
    rumors: list[Rumor]
    active_shocks: list[ActiveShock]
    boycotts: list[Boycott]
    cognition: CognitionMeter
