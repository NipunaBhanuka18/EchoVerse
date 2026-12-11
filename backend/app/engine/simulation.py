"""WorldEngine — the deterministic heart of EchoVerse.

One tick = one game minute (150 ms wall-clock at 1x). Movement, needs, work,
wages, prices, BDI deliberation and market bargaining are pure Python driven
by a seeded RNG: given the same seed and the same cognition outputs, two runs
are identical.

Neuro-symbolic split:
* **Symbolic (every tick, $0):** BDI cycle (`engine/bdi.py`) picks and executes
  multi-step intentions; repeated Prisoner's Dilemma (`engine/game_theory.py`)
  settles every market trade.
* **Neural (rare, gated):** the `CognitiveGatekeeper` is asked for words only on
  proximity encounters, betrayals, God Mode shocks, and the one news bulletin
  that announces a new trade boycott. Its answers are intents that nudge
  deliberation — never coordinates or money.

Phase 3: hourly checkpoints feed a time-travel `Timeline` (`engine/history.py`),
communities boycott merchants they've stopped trusting (`game_theory`), and the
trust graph is analysed on demand (`engine/network.py`).
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import logging
import math
import random
import re
import zlib
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field

from app.brain.gatekeeper import CognitiveGatekeeper
from app.brain.situation import CognitionResult, Situation
from app.engine import bdi, game_theory, network
from app.engine.economy import BREAD, TICKS_PER_HOUR, Economy
from app.engine.history import Checkpoint, Timeline
from app.engine.metrics import DEPRIVATION_HUNGER, FULL, Ablation, EngineStats
from app.engine.map_grid import HOMES, MapGrid, SearchTrace, Tile
from app.engine.residents import (
    DAY,
    MAX_VISITORS,
    RESIDENTS,
    VISITOR_FALLBACK_NAMES,
    VISITOR_GREED,
    VISITOR_NAME_MAX,
    VISITOR_SCHEDULE,
    VISITOR_TEMPERAMENT,
    VISITOR_TRAITS,
    VISITOR_WALLET,
    ResidentSeed,
    Schedule,
)
from app.schemas.world import (
    Activity,
    ActiveShock,
    AgentFrame,
    AgentRole,
    AgentState,
    BDIState,
    BDITrace,
    Beliefs,
    Boycott,
    Clock,
    Conversation,
    DecisionAction,
    DecisionRecord,
    Desires,
    Effect,
    GodModeEvent,
    Headline,
    HistoryFrame,
    HistoryTimeline,
    MarketPoint,
    Move,
    NudgeAck,
    NudgeAction,
    PlanCandidate,
    Personality,
    ResourceType,
    Rumor,
    RumorHop,
    SandboxAck,
    SandboxCommand,
    ScenarioAck,
    ScientificMetrics,
    ShockType,
    SocialPost,
    SpeechBubble,
    TimelineMarker,
    TraceContext,
    TradeEvent,
    TradeOutcome,
    TrustNetwork,
    WorldDelta,
    WorldSnapshot,
    XRayView,
    ZoneName,
)

log = logging.getLogger("echoverse.engine")

START_MINUTE = 6 * 60  # Day 1 begins at 06:00
WALK_SPEED = 0.3  # tiles per tick on cost-1.0 terrain
ENCOUNTER_RADIUS = 1.15
TALK_TICKS = 30
BUBBLE_TICKS = 45
OVERRIDE_TICKS = TICKS_PER_HOUR
SHOCK_TICKS = 2 * 24 * TICKS_PER_HOUR  # temporary shocks last two game days
HOARDER_MEMORY_TICKS = 2 * 24 * TICKS_PER_HOUR
TRADE_RETRY_TICKS = 30
MAX_MEMORIES = 12
MAX_POSTS = 200
MAX_LOG = 120
MAX_HISTORY = 24 * 14
MAX_EFFECTS_PER_FRAME = 40

HUNGER_AWAKE, HUNGER_ASLEEP = 0.07, 0.035
ENERGY_AWAKE, ENERGY_WORK, ENERGY_SLEEP = 0.05, 0.08, 0.2
BREAD_SATIETY = 35.0
HUNGRY_AT = 60.0
BUY_QTY = 2
DEFAULT_TAX = 0.05
# "The EchoVerse Gazette": front-page triggers (deterministic, no LLM).
INFLATION_ALERT = 1.8  # bread ≥ +80% over its base price…
INFLATION_REARM = 1.5  # …and re-arms only after falling back below +50% (no spam)
RUMOR_HEADLINE_REACH = 5
MAX_HEADLINES = 30
BOYCOTT_TICKS = game_theory.BOYCOTT_HOURS * TICKS_PER_HOUR
BOYCOTT_GRACE_TICKS = game_theory.BOYCOTT_COOLDOWN_HOURS * TICKS_PER_HOUR
VISITOR_PREFIX = "v"  # custom residents are v01, v02, …; founders are a01–a16
# Visitor nudges (external input, like God Mode: no cognition, no RNG draws).
NUDGE_TICKS = 3 * TICKS_PER_HOUR  # a market nudge holds until they trade (or 3 game hours pass)
NUDGE_COOLDOWN_TICKS = TICKS_PER_HOUR // 2  # per resident and action, in game time (paused = no repeats)
NUDGE_STIMULUS = 50.0
NUDGE_SOCIAL_RADIUS = 4.0  # tiles: "nearest resident within whispering distance"
# Harmless small-town gossip a nudged resident can start when they know nothing new to share.
# It names nobody, so it can never be weaponized against a resident's trust.
TOWN_GOSSIP: tuple[str, ...] = (
    "The farms are expecting a bumper harvest next week.",
    "Someone saw a shooting star over the mine last night.",
    "The Herald is working on a big story about the market.",
    "A travelling band might play in the square soon.",
    "There's talk of digging a new well near the houses.",
    "A miner found a strange old coin in the deep seam.",
)

WORK_ZONE: dict[AgentRole, ZoneName] = {
    AgentRole.FARMER: ZoneName.FARM,
    AgentRole.MINER: ZoneName.MINE,
    AgentRole.MERCHANT: ZoneName.MARKET,
    AgentRole.GUARD: ZoneName.TOWN_SQUARE,
    AgentRole.JOURNALIST: ZoneName.TOWN_SQUARE,
}

# Deterministic sentiment check for whispered rumors (no LLM): damaging claims lower trust in their subject.
NEGATIVE_RUMOR = re.compile(
    r"hoard|cheat|steal|stole|thie[fv]|poison|goug|ripp?(ed|ing|s)? off|scam|liar|\blie[sd]?\b|fraud|\brob|"
    r"corrupt|rigg|\bhid(e|es|ing)\b|greed|overcharg|short-chang|crook|swindl|cartel|price[- ]?fix"
)
NAME_TITLES = frozenset({"Captain"})

LISTENER_REACTIONS = {
    "warm": ("Ha, true!", "Agreed!", "Good to hear.", "You're right."),
    "cold": ("Hmph.", "If you say so...", "Whatever.", "Not convinced."),
    "rumor": ("No way!", "Really?!", "I must tell someone...", "Is that true?"),
    "defensive": ("That's business.", "Prove it!", "Prices are prices.", "Sore loser."),
}


def clock_at(tick: int) -> Clock:
    m = START_MINUTE + tick
    return Clock(tick=tick, day=1 + m // 1440, hour=(m // 60) % 24, minute=m % 60)


def in_window(hour: int, start: int, end: int) -> bool:
    """Is `hour` within [start, end) on a 24h clock (wraps past midnight)?"""
    start, end = start % 24, end % 24
    return start <= hour < end if start <= end else hour >= start or hour < end


@dataclass(slots=True)
class Runtime:
    """Engine-private per-agent state (never serialized)."""

    schedule: Schedule
    path: list[Tile] = field(default_factory=list)
    goal: Tile | None = None
    override: DecisionAction | None = None
    override_until: int = 0
    override_fresh: bool = False
    nudge_until: int = 0  # visitor "Go to Market" nudge active until this tick (cleared once they trade)
    nudge_fresh: bool = False  # a nudge just arrived: re-deliberate on the next think
    talk_until: int = 0
    busy_until: int = 0
    trade_retry_at: int = 0
    leisure_spot: Tile | None = None
    earned: float = 0.0
    hoarder_seen: dict[str, int] = field(default_factory=dict)
    last_reason: str | None = None
    last_reason_tick: int | None = None
    decisions: deque[DecisionRecord] = field(default_factory=lambda: deque(maxlen=8))


class WorldEngine:
    def __init__(
        self,
        gatekeeper: CognitiveGatekeeper,
        seed: int = 42,
        tick_interval_ms: int = 150,
        warmup_ticks: int = 24 * TICKS_PER_HOUR,
        ablation: Ablation = FULL,
    ) -> None:
        self.gatekeeper = gatekeeper
        self.ablation = ablation
        self.seed = seed
        self.warmup_ticks = warmup_ticks - warmup_ticks % TICKS_PER_HOUR
        self._warming = False
        self.tick_interval = tick_interval_ms / 1000.0
        self.grid = MapGrid()
        self.paused = False
        self.speed = 1.0
        self.lifetime_ticks = 0  # ticks run this process (excl. warm-up); survives resets like the meter
        self._subscribers: set[asyncio.Queue[tuple[str, str]]] = set()
        self._task: asyncio.Task[None] | None = None
        # Visitor ids (v01, v02, …) only ever count up, even across resets and forks,
        # so a recycled resident's id is never handed to someone else.
        self._visitor_seq = 0
        # Session worlds don't tick while nobody watches them (zero CPU for idle visitors).
        self.run_unwatched = True
        # Set on clones of a pre-warmed template: `reset()` copies it instead of re-running
        # the 1-day warm-up (~1.3 s of blocking CPU), see `app/sessions.py`.
        self._pristine: dict[str, object] | None = None
        infra = set(self.__dict__)
        self.reset()
        # Everything `reset()` creates is world state (what a pristine copy must restore).
        self._world_keys = frozenset(set(self.__dict__) - infra)

    # ══ Lifecycle ═════════════════════════════════════════════════════════════
    def pristine_state(self) -> dict[str, object]:
        """The current world state (by reference) for `_pristine`; only for a template that never ticks."""
        return {k: self.__dict__[k] for k in self._world_keys}

    def reset(self) -> None:
        if self._pristine is not None:  # identical to a fresh warm-up from the same seed, in ~10 ms
            self.__dict__.update(copy.deepcopy(self._pristine))
            self.gatekeeper.reset_cooldowns()
            return
        self.rng = random.Random(self.seed)
        self.trade_rng = random.Random(self.seed * 7919 + 1)  # separate stream for bargaining
        self.tick = 0
        self.economy = Economy()
        self.agents: dict[str, AgentState] = {}
        self.rt: dict[str, Runtime] = {}
        self.posts: deque[SocialPost] = deque(maxlen=MAX_POSTS)
        self.conversations: deque[Conversation] = deque(maxlen=MAX_LOG)
        self.trades: deque[TradeEvent] = deque(maxlen=MAX_LOG)
        self.trade_memory: dict[tuple[str, str], deque[dict[str, Move]]] = {}
        self.history: deque[MarketPoint] = deque(maxlen=MAX_HISTORY)
        self.bubbles: dict[str, SpeechBubble] = {}
        self.rumors: dict[str, Rumor] = {}
        self.shocks: list[ActiveShock] = []
        self.boycotts: dict[str, Boycott] = {}
        self._boycott_grace: dict[str, int] = {}  # merchant id → tick a new boycott may form
        self.cartel: str | None = None  # "Bread Cartel" scenario: this merchant has cornered the bread trade
        self.base_tax = DEFAULT_TAX  # sandbox-tunable; a TAX_HIKE shock temporarily overrides it
        self.headlines: deque[Headline] = deque(maxlen=MAX_HEADLINES)
        self._inflation_alert = False
        self.stats = EngineStats()
        self.timeline = Timeline()
        self._seq = 0
        self._tax_override: float | None = None
        self._adjacent: set[tuple[str, str]] = set()
        self._new_posts: list[SocialPost] = []
        self._new_convos: list[Conversation] = []
        self._new_trades: list[TradeEvent] = []
        self._new_points: list[MarketPoint] = []
        self._new_headlines: list[Headline] = []
        self._effects: list[Effect] = []
        self._nudged: dict[tuple[str, str], int] = {}  # (agent, action) → tick of the last applied nudge
        self.gatekeeper.reset_cooldowns()

        work_slots = self._allocate_work_tiles()
        for seed, home in zip(RESIDENTS, HOMES, strict=True):
            self._spawn(seed, home, work_slots[seed.id])
        self._reference_wallets = sum(a.wallet for a in self.agents.values())
        self.economy.set_money_factor(self._reference_wallets, self._reference_wallets)
        if self.warmup_ticks:
            self._warm_up()
        self.history.append(self._market_point())
        self.timeline.record(self._capture())  # tick 0: you can always fork back to Day 1

    def _warm_up(self) -> None:
        """Run one silent, deterministic day of physics + economy before Day 1.

        A cold start has empty order books, an empty 24h GDP window and
        un-hungry residents, which used to crash bread ~50% on the first
        evening. Warming up reaches the steady-state rhythm first. Cognition is
        disabled throughout (no encounters, no betrayal calls — zero LLM cost),
        and all social state is wiped afterwards so the story starts fresh.
        """
        self._warming = True
        try:
            for _ in range(self.warmup_ticks):
                self.step()
        finally:
            self._warming = False
        offset = self.tick
        for rt in self.rt.values():
            rt.talk_until = max(0, rt.talk_until - offset)
            rt.busy_until = max(0, rt.busy_until - offset)
            rt.override_until = max(0, rt.override_until - offset)
            rt.nudge_until = max(0, rt.nudge_until - offset)
            rt.trade_retry_at = max(0, rt.trade_retry_at - offset)
            rt.hoarder_seen.clear()
        for a in self.agents.values():
            a.memories.clear()
            a.bdi.beliefs.trust_scores.clear()
            a.bdi.beliefs.known_hoarders.clear()
            if a.bdi.intention is not None:
                a.bdi.intention.since_tick = max(0, a.bdi.intention.since_tick - offset)
        self.tick = 0  # offset is whole days → same time of day (06:00)
        self.trade_memory.clear()
        self.posts.clear()
        self.conversations.clear()
        self.trades.clear()
        self.history.clear()
        self.bubbles.clear()
        self.boycotts.clear()
        self._boycott_grace.clear()
        self.headlines.clear()
        self._inflation_alert = False
        self._adjacent = set()
        self._drain_pending()

    def _allocate_work_tiles(self) -> dict[str, Tile]:
        """Spread co-workers out (checkerboard) so they don't chat all shift."""
        slots: dict[str, Tile] = {}
        for zone in ZoneName:
            tiles = [t for t in self.grid.zone_tiles(zone) if (t[0] + t[1]) % 2 == 0]
            workers = [r for r in RESIDENTS if WORK_ZONE[r.role] is zone]
            if not workers:
                continue
            step = max(1, len(tiles) // len(workers))
            for i, r in enumerate(workers):
                slots[r.id] = tiles[(i * step + step // 2) % len(tiles)]
        return slots

    def _spawn(self, s: ResidentSeed, home: Tile, work: Tile, *,
               vitals: tuple[float, float] | None = None) -> AgentState:
        if vitals is None:  # founding residents: two draws from the world RNG, in this order
            hunger = round(self.rng.uniform(45, 68), 2)
            energy = round(self.rng.uniform(70, 95), 2)
        else:
            hunger, energy = vitals
        greed = s.greed if s.greed is not None else bdi.TEMPERAMENT_GREED[s.temperament]
        agent = AgentState(
            id=s.id,
            name=s.name,
            role=s.role,
            personality=Personality(temperament=s.temperament, traits=list(s.traits), bio=s.bio, greed=greed),
            x=float(home[0]),
            y=float(home[1]),
            home=home,
            work=work,
            # Steady-state wake-up hunger (~45–68) so day 1 has a normal breakfast rush
            # instead of a glut that crashes the bread price by evening.
            hunger=hunger,
            energy=energy,
            wallet=float(s.wallet),
            inventory={ResourceType.BREAD: s.bread, ResourceType.ORE: 0},
            bdi=BDIState(
                beliefs=Beliefs(perceived_bread_price=self.economy.base_prices[BREAD]),
                desires=Desires(survival=0, wealth=0, reputation=0),
            ),
        )
        agent.bdi.desires = bdi.appraise(agent, bread_base_price=self.economy.base_prices[BREAD])
        self.agents[s.id] = agent
        self.rt[s.id] = Runtime(schedule=s.schedule)
        return agent

    async def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="world-engine")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            started = loop.time()
            if not self.paused and (self.run_unwatched or self._subscribers):
                try:
                    steps = max(1, round(self.speed)) if self.speed >= 1 else 1
                    for _ in range(steps):
                        self.step()
                    self._broadcast("delta", self.delta().model_dump_json())
                except Exception:  # never let one bad tick kill the world
                    log.exception("tick %s failed", self.tick)
            interval = self.tick_interval if self.speed >= 1 else self.tick_interval / self.speed
            await asyncio.sleep(max(0.0, interval - (loop.time() - started)))

    # ══ Clock ═════════════════════════════════════════════════════════════════
    @property
    def clock(self) -> Clock:
        return clock_at(self.tick)

    # ══ The tick ══════════════════════════════════════════════════════════════
    def step(self) -> None:
        self.tick += 1
        if not self._warming:
            self.lifetime_ticks += 1
        clock = self.clock
        hour_changed = clock.minute == 0

        for result in self.gatekeeper.drain():
            self._apply_cognition(result)

        self._refresh_shocks()

        counting = not self._warming
        actual_bread = self.economy.prices[BREAD]
        for agent in self.agents.values():
            self._update_needs(agent)
            self._think(agent, clock.hour, hour_changed)
            self._move(agent)
            self._act(agent)
            agent.mood = self._mood(agent)
            if counting:
                st = self.stats
                st.agent_ticks += 1
                st.deprived_agent_ticks += agent.hunger >= DEPRIVATION_HUNGER
                st.belief_error_sum += abs(agent.bdi.beliefs.perceived_bread_price - actual_bread)

        # A boycotted merchant is cut out of the town's trade: no commission share.
        merchants = [a for a in self.agents.values()
                     if a.role is AgentRole.MERCHANT and a.activity is Activity.WORKING
                     and a.id not in self.boycotts]
        pool = self.economy.take_merchant_commission(len(merchants))
        for m in merchants:
            m.wallet += pool / len(merchants)
            self.rt[m.id].earned += pool / len(merchants)

        self.economy.tick_decay()
        self.economy.set_money_factor(sum(a.wallet for a in self.agents.values()), self._money_reference())
        self.economy.update_prices()
        if not self._warming:
            self._check_inflation()

        self._detect_encounters()

        if self.tick % TICKS_PER_HOUR == 0:
            self.economy.close_hour()
            point = self._market_point()
            self.history.append(point)
            self._new_points.append(point)
            if not self._warming:
                self._update_boycotts()
            for a in self.agents.values():
                rt = self.rt[a.id]
                if rt.earned >= 0.5:
                    self._effect("coins", a.id, f"+{rt.earned:.1f}c")
                rt.earned = 0.0

        self.bubbles = {k: b for k, b in self.bubbles.items() if b.expires_tick > self.tick}
        # Checkpoint the exact end-of-tick state (nothing below this line may mutate the world).
        if self.tick % TICKS_PER_HOUR == 0 and not self._warming:
            self.timeline.record(self._capture())

    # ── Needs ────────────────────────────────────────────────────────────────
    def _update_needs(self, a: AgentState) -> None:
        asleep = a.activity is Activity.SLEEPING
        a.hunger = min(100.0, a.hunger + (HUNGER_ASLEEP if asleep else HUNGER_AWAKE))
        if asleep:
            a.energy = min(100.0, a.energy + ENERGY_SLEEP)
        else:
            drain = ENERGY_WORK if a.activity is Activity.WORKING else ENERGY_AWAKE
            if a.hunger >= 95:
                drain += 0.05
            a.energy = max(0.0, a.energy - drain)
        # Reflex: eat from pocket whenever hungry and holding bread (not while asleep).
        if not asleep and a.hunger >= HUNGRY_AT and a.inventory[BREAD] > 0:
            self._eat(a)

    def _eat(self, a: AgentState) -> None:
        a.inventory[BREAD] -= 1
        before = a.hunger
        a.hunger = max(0.0, a.hunger - BREAD_SATIETY)
        self.rt[a.id].busy_until = self.tick + 5
        a.activity = Activity.EATING
        self._effect("hunger", a.id, f"🍞 −{before - a.hunger:.0f}")

    def _mood(self, a: AgentState) -> str:
        b = a.bdi
        inflation = b.beliefs.perceived_bread_price / self.economy.base_prices[BREAD]
        if a.hunger >= 90:
            return "starving"
        if a.energy < 15:
            return "exhausted"
        if b.desires.survival >= 0.7 and (inflation >= 1.5 or a.wallet < 5):
            return "panicked"
        if b.beliefs.known_hoarders and min(
            (b.beliefs.trust_scores.get(h, 0.0) for h in b.beliefs.known_hoarders), default=0.0
        ) < -0.2:
            return "suspicious"
        if a.wallet < 5:
            return "broke"
        if a.personality.greed >= 0.6 and b.desires.wealth >= max(b.desires.survival, b.desires.reputation):
            return "greedy"
        if a.hunger < 50 and a.energy > 40:
            return "happy"
        return "content"

    # ── BDI cycle ────────────────────────────────────────────────────────────
    def _market_spot(self, a: AgentState) -> Tile:
        tiles = self.grid.zone_tiles(ZoneName.MARKET)
        return tiles[int(a.id[1:]) % len(tiles)]

    def _square_spot(self, a: AgentState) -> Tile:
        rt = self.rt[a.id]
        if rt.leisure_spot is None:
            rt.leisure_spot = self.rng.choice(self.grid.zone_tiles(ZoneName.TOWN_SQUARE))
        return rt.leisure_spot

    def _step_target(self, a: AgentState, step: str) -> Tile | None:
        match step:
            case "walk_market":
                return self._market_spot(a)
            case "walk_work":
                return a.work
            case "walk_home":
                return a.home
            case "walk_square":
                return self._square_spot(a)
        return None

    def _context(self, a: AgentState, hour: int) -> bdi.Context:
        rt = self.rt[a.id]
        sch = rt.schedule
        price = self.economy.prices[BREAD]
        return bdi.Context(
            tick=self.tick,
            sleep_window=in_window(hour, sch.sleep, sch.wake),
            on_shift=in_window(hour, sch.work_start, sch.work_end),
            leisure=in_window(hour, sch.work_end, sch.sleep),
            has_bread=a.inventory[BREAD] > 0,
            can_shop=a.wallet >= price and self.tick >= rt.trade_retry_at,
            bread_price=price,
            bread_base_price=self.economy.base_prices[BREAD],
            override=rt.override,
            nudge_market=self.tick < rt.nudge_until,
        )

    def _think(self, a: AgentState, hour: int, hour_changed: bool) -> None:
        rt = self.rt[a.id]
        if self.tick < rt.talk_until or self.tick < rt.busy_until:
            return
        sch = rt.schedule
        mind = a.bdi
        here = (round(a.x), round(a.y))

        # 1. Perceive
        if self.ablation.bdi:
            bdi.perceive(mind.beliefs, actual_bread_price=self.economy.prices[BREAD],
                         at_market=self.grid.zone_at(here) is ZoneName.MARKET)
        else:  # ablation: no belief model, perfect information
            mind.beliefs.perceived_bread_price = self.economy.prices[BREAD]
        for hid, seen in list(rt.hoarder_seen.items()):
            if self.tick - seen > HOARDER_MEMORY_TICKS:
                del rt.hoarder_seen[hid]
                mind.beliefs.known_hoarders.remove(hid)

        # 2. Appraise
        mind.desires = bdi.appraise(a, bread_base_price=self.economy.base_prices[BREAD])

        # 3–4. Reconsider & deliberate
        if rt.override and self.tick >= rt.override_until:
            rt.override = None
        if hour == sch.sleep % 24 and hour_changed:
            rt.leisure_spot = None  # pick a fresh hangout spot tomorrow
        override_changed, rt.override_fresh = rt.override_fresh, False
        nudged, rt.nudge_fresh = rt.nudge_fresh, False

        reason = bdi.reconsider_reason(mind.intention, mind.desires, hour_changed=hour_changed,
                                       override_changed=override_changed, nudged=nudged)
        if reason is None and not self.ablation.bdi:
            reason = "myopic"  # ablation: no commitment, re-deliberate every tick
        if reason is not None:
            self._deliberate(a, hour, reason)

        # Steer toward the current plan step.
        step = bdi.current_step(mind.intention)
        target = self._step_target(a, step) if step else None
        if target is not None and target != rt.goal:
            rt.goal = target
            path = self.grid.astar(here, target)
            rt.path = path[1:] if path else []

    def _deliberate(self, a: AgentState, hour: int, reason: str) -> None:
        """Steps 3–4 of the BDI cycle: re-deliberate and commit to the winner if it changed."""
        rt = self.rt[a.id]
        mind = a.bdi
        fresh = bdi.deliberate(a, mind.desires, self._context(a, hour))
        cur = mind.intention
        switched = cur is None or cur.status != "active" or fresh.goal is not cur.goal
        rt.last_reason, rt.last_reason_tick = reason, self.tick
        if switched:
            rt.decisions.append(DecisionRecord(tick=self.tick, reason=reason, goal=fresh.goal,
                                               utility=fresh.utility, source=fresh.source))
        if not self._warming:
            st = self.stats
            st.deliberations += 1
            st.reconsider_reasons[reason] += 1
            if switched:
                st.intentions_adopted += 1
                st.intentions_nudged += fresh.source == "cognition"
                if cur is not None:
                    # A plan ending in a durative step (work, sleep, mingle…) never flips to
                    # "done": it is *achieved* once execution reaches that final step.
                    reached_end = (cur.step >= len(cur.plan) - 1
                                   and cur.plan[-1] in bdi.DURATIVE_STEPS)
                    if cur.status == "done" or (cur.status == "active" and reached_end):
                        st.intentions_completed += 1
                    elif cur.status == "failed":
                        st.intentions_failed += 1
                    else:
                        st.intentions_abandoned += 1
        if switched:
            mind.intention = fresh
            rt.goal, rt.path = None, []

    def _deliberate_now(self, a: AgentState, reason: str) -> None:
        """Between ticks (spawn, nudge): appraise and deliberate immediately, so the new
        intention is visible right away instead of on the next tick. Pure, no RNG draws."""
        a.bdi.desires = bdi.appraise(a, bread_base_price=self.economy.base_prices[BREAD])
        self._deliberate(a, self.clock.hour, reason)

    # ── Movement ─────────────────────────────────────────────────────────────
    def _move(self, a: AgentState) -> None:
        rt = self.rt[a.id]
        if self.tick < rt.talk_until or self.tick < rt.busy_until or not rt.path:
            return
        nxt = rt.path[0]
        speed = WALK_SPEED / (self.grid.cost(nxt) or 1.0)
        dx, dy = nxt[0] - a.x, nxt[1] - a.y
        dist = math.hypot(dx, dy)
        if dist <= speed:
            a.x, a.y = float(nxt[0]), float(nxt[1])
            rt.path.pop(0)
        else:
            a.x = round(a.x + dx / dist * speed, 4)
            a.y = round(a.y + dy / dist * speed, 4)
        a.activity = Activity.WALKING

    # ── Executing the plan step ──────────────────────────────────────────────
    def _act(self, a: AgentState) -> None:
        rt = self.rt[a.id]
        if self.tick < rt.talk_until:
            a.activity = Activity.TALKING
            return
        if self.tick < rt.busy_until or rt.path:
            return
        intention = a.bdi.intention
        step = bdi.current_step(intention)
        if step is None or intention is None:
            a.activity = Activity.IDLE
            return
        match step:
            case s if s.startswith("walk_"):
                a.activity = Activity.IDLE
                bdi.advance(intention)
            case "work":
                a.activity = Activity.WORKING
                self.economy.produce(a.role)
                wage = self.economy.pay_wage_tick(a.role)
                a.wallet += wage
                rt.earned += wage
            case "sleep" | "rest":
                a.activity = Activity.SLEEPING
            case "trade":
                self._trade(a)
                rt.nudge_until = 0  # the market nudge is fulfilled by one visit to the stalls
                bdi.advance(intention)
            case "eat":
                if a.inventory[BREAD] > 0:
                    self._eat(a)
                    bdi.advance(intention)
                else:
                    intention.status = "failed"
            case _:  # mingle / idle
                a.activity = Activity.IDLE

    # ══ Market bargaining (repeated Prisoner's Dilemma) ═══════════════════════
    def _trust(self, a: AgentState, other_id: str) -> float:
        return a.bdi.beliefs.trust_scores.get(other_id, 0.0)

    def _adjust_trust(self, a: AgentState, other_id: str, delta: float) -> None:
        if delta:
            a.bdi.beliefs.trust_scores[other_id] = _clamp(self._trust(a, other_id) + delta)

    def _trade(self, buyer: AgentState) -> None:
        rt = self.rt[buyer.id]
        e = self.economy
        price = e.prices[BREAD]
        buyer.activity = Activity.SHOPPING
        rt.busy_until = self.tick + 8
        if not self._warming:
            self.stats.trade_attempts += 1

        if int(e.supply[BREAD]) < 1 or buyer.wallet < price:
            e.note_unfilled(BREAD, BUY_QTY)
            e.unmet[BREAD] += BUY_QTY
            rt.trade_retry_at = self.tick + TRADE_RETRY_TICKS
            self._remember(buyer, f"Market had no bread I could afford ({price:.2f}c).")
            return

        hoarders = set(buyer.bdi.beliefs.known_hoarders)
        sellers = [m for m in self.agents.values()
                   if m.role is AgentRole.MERCHANT and m.id != buyer.id
                   and m.id not in self.boycotts  # villagers refuse to bargain with them
                   and m.activity is not Activity.SLEEPING
                   and self.grid.zone_at((round(m.x), round(m.y))) is ZoneName.MARKET]
        if not self.ablation.bargaining:
            sellers = []  # ablation: plain stall purchases only
        # A cornered market: while the cartel's stall is open, rivals can't sell bread.
        if self.cartel and any(m.id == self.cartel for m in sellers):
            sellers = [m for m in sellers if m.id == self.cartel]
        if not sellers:
            p = e.buy(BREAD, BUY_QTY, buyer.wallet)
            buyer.wallet -= p.cost
            buyer.inventory[BREAD] += p.bought
            if not self._warming:
                self.stats.trade_successes += p.bought > 0
            if p.bought:
                self._effect("spend", buyer.id, f"−{p.cost:.1f}c")
            self._record_trade(buyer, None, None, None, TradeOutcome.STALL, p.bought, p.unit_price,
                               p.cost, 0.0, 0.0, 0.0)
            return

        # Partner selection: the merchant you trust most (known cheats penalised).
        seller = max(sellers, key=lambda m: (self._trust(buyer, m.id) - (0.5 if m.id in hoarders else 0.0),
                                             -int(m.id[1:])))
        key = (buyer.id, seller.id) if buyer.id < seller.id else (seller.id, buyer.id)
        memory = self.trade_memory.setdefault(key, deque(maxlen=10))
        last = memory[-1] if memory else None
        scarcity = max(0.0, min(1.0, 1.0 - e.supply[BREAD] / 40.0))
        b_view = game_theory.PlayerView(
            greed=buyer.personality.greed, urgency=buyer.hunger / 100.0,
            trust=self._trust(buyer, seller.id), opponent_last=last.get(seller.id) if last else None)
        s_view = game_theory.PlayerView(
            greed=seller.personality.greed, urgency=scarcity,
            trust=self._trust(seller, buyer.id), opponent_last=last.get(buyer.id) if last else None)
        b_move = game_theory.choose_move(b_view, self.trade_rng)
        s_move = game_theory.choose_move(s_view, self.trade_rng)
        memory.append({buyer.id: b_move, seller.id: s_move})
        deal = game_theory.settle(b_move, s_move)

        self._adjust_trust(buyer, seller.id, deal.buyer_trust_delta)
        self._adjust_trust(seller, buyer.id, deal.seller_trust_delta)

        if deal.price_multiplier is None:  # deadlock
            e.note_unfilled(BREAD, BUY_QTY)
            rt.trade_retry_at = self.tick + TRADE_RETRY_TICKS
            self._effect("deadlock", buyer.id, "✖ deadlock")
            self._effect("deadlock", seller.id, "✖")
            self._remember(buyer, f"Haggling with {seller.name.split()[0]} went nowhere. No bread.")
            self._record_trade(buyer, seller, b_move, s_move, deal.outcome, 0, price, 0.0, 0.0,
                               deal.buyer_trust_delta, deal.seller_trust_delta)
            return

        mult = deal.price_multiplier
        p = e.buy(BREAD, BUY_QTY, buyer.wallet / mult)
        paid = round(p.cost * mult, 4)
        if not self._warming:
            self.stats.trade_successes += p.bought > 0
        transfer = paid - p.cost  # >0: seller pockets the gouge; <0: seller covers the stiff
        buyer.wallet -= paid
        buyer.inventory[BREAD] += p.bought
        seller.wallet += transfer
        surplus = round(abs(transfer), 2)
        self._record_trade(buyer, seller, b_move, s_move, deal.outcome, p.bought, p.unit_price, paid,
                           surplus, deal.buyer_trust_delta, deal.seller_trust_delta)

        if deal.outcome is TradeOutcome.FAIR:
            self._effect("trade_fair", buyer.id, "🤝")
            self._effect("spend", buyer.id, f"−{paid:.1f}c")
        elif deal.outcome is TradeOutcome.SELLER_DEFECTED:
            self._betrayal(victim=buyer, defector=seller, surplus=surplus,
                           grievance=f"Charged me {surplus:.2f}c extra for bread.")
        else:
            self._betrayal(victim=seller, defector=buyer, surplus=surplus,
                           grievance=f"Short-changed me {surplus:.2f}c at my stall.")

    def _betrayal(self, *, victim: AgentState, defector: AgentState, surplus: float, grievance: str) -> None:
        beliefs = victim.bdi.beliefs
        if defector.id not in beliefs.known_hoarders:
            beliefs.known_hoarders.append(defector.id)
        self.rt[victim.id].hoarder_seen[defector.id] = self.tick
        self._effect("betrayal", victim.id, "⚡ betrayed!")
        self._effect("coins", defector.id, f"+{surplus:.1f}c")
        self._remember(victim, f"{defector.name.split()[0]} cheated me: {grievance}")
        if not self._warming:
            self._mark("betrayal", f"{defector.name.split()[0]} cheated {victim.name.split()[0]} ({surplus:.2f}c)")
        # Dramatic moment → the only market event allowed to reach cognition.
        if self._cognition_on and self.gatekeeper.try_betrayal(victim.id, defector.id):
            self._submit(self._situation(victim, defector, kind="betrayal", grievance=grievance))

    def _record_trade(self, buyer: AgentState, seller: AgentState | None, b_move: Move | None,
                      s_move: Move | None, outcome: TradeOutcome, qty: int, unit_price: float,
                      paid: float, surplus: float, b_delta: float, s_delta: float) -> None:
        c = self.clock
        self._seq += 1
        ev = TradeEvent(
            id=self._seq, tick=self.tick, day=c.day, hour=c.hour, minute=c.minute,
            buyer_id=buyer.id, buyer_name=buyer.name,
            seller_id=seller.id if seller else None, seller_name=seller.name if seller else None,
            buyer_move=b_move, seller_move=s_move, outcome=outcome, qty=qty,
            unit_price=round(unit_price, 3), paid=round(paid, 2), surplus=surplus,
            buyer_trust_delta=b_delta, seller_trust_delta=s_delta,
        )
        self.trades.append(ev)
        self._new_trades.append(ev)

    # ══ Cognition triggers ════════════════════════════════════════════════════
    @property
    def _cognition_on(self) -> bool:
        return not self._warming and self.ablation.cognition

    def _submit(self, situation: Situation, *, smart: bool = False) -> None:
        """The engine's only route to cognition (counted for R_avoid)."""
        self.stats.cognition_requests += 1
        self.gatekeeper.submit(situation, smart=smart)

    def _detect_encounters(self) -> None:
        if not self._cognition_on:
            return
        awake = [a for a in self.agents.values()
                 if a.activity is not Activity.SLEEPING and self.tick >= self.rt[a.id].talk_until]
        adjacent: set[tuple[str, str]] = set()
        engaged: set[str] = set()
        for i, a in enumerate(awake):
            for b in awake[i + 1:]:
                if math.hypot(a.x - b.x, a.y - b.y) > ENCOUNTER_RADIUS:
                    continue
                pair = (a.id, b.id)
                adjacent.add(pair)
                if a.id in engaged or b.id in engaged:
                    continue
                if self.gatekeeper.try_encounter(a.id, b.id, newly_met=pair not in self._adjacent):
                    engaged.update(pair)
                    self._begin_conversation(a, b)
        self._adjacent = adjacent

    def _begin_conversation(self, a: AgentState, b: AgentState) -> None:
        # The more talkative resident speaks; one decision per encounter.
        talkative = ("gossipy", "cheerful", "ambitious", "anxious", "grumpy", "stoic")
        rank = {t: i for i, t in enumerate(talkative)}
        speaker, listener = sorted((a, b), key=lambda x: (rank[x.personality.temperament.value], x.id))
        for ag in (speaker, listener):
            self.rt[ag.id].talk_until = self.tick + TALK_TICKS
            ag.activity = Activity.TALKING
        self._submit(self._situation(speaker, listener, kind="encounter"))

    def _situation(
        self,
        a: AgentState,
        partner: AgentState | None,
        *,
        kind: str,
        shock: ShockType | None = None,
        shock_message: str | None = None,
        grievance: str | None = None,
    ) -> Situation:
        c = self.clock
        rumor = None
        if partner is not None and kind == "encounter":
            mine = a.bdi.beliefs.active_rumors
            unknown = [r for r in mine if r not in partner.bdi.beliefs.active_rumors]
            if unknown:
                rumor = self.rumors[unknown[-1]].text
        return Situation(
            kind=kind,  # type: ignore[arg-type]
            tick=self.tick,
            day=c.day,
            hour=c.hour,
            speaker_id=a.id,
            speaker_name=a.name,
            role=a.role,
            temperament=a.personality.temperament,
            traits=a.personality.traits,
            bio=a.personality.bio,
            hunger=round(a.hunger, 1),
            energy=round(a.energy, 1),
            wallet=round(a.wallet, 2),
            bread_in_pocket=a.inventory[BREAD],
            mood=a.mood,
            recent_memories=a.memories[-4:],
            partner_id=partner.id if partner else None,
            partner_name=partner.name if partner else None,
            partner_role=partner.role if partner else None,
            trust_in_partner=self._trust(a, partner.id) if partner else 0.0,
            bread_price=round(self.economy.prices[BREAD], 3),
            bread_base_price=self.economy.base_prices[BREAD],
            ore_price=round(self.economy.prices[ResourceType.ORE], 3),
            ore_base_price=self.economy.base_prices[ResourceType.ORE],
            tax_rate=self.economy.tax_rate,
            shock=shock,
            shock_message=shock_message,
            rumor_to_share=rumor,
            grievance=grievance,
        )

    def _apply_cognition(self, res: CognitionResult) -> None:
        s, d = res.situation, res.decision
        speaker = self.agents.get(s.speaker_id)
        if speaker is None:  # stale result from before a reset
            return
        rt = self.rt[speaker.id]
        c = self.clock
        stamp = f"D{c.day} {c.hour:02d}:{c.minute:02d}"

        self.bubbles[speaker.id] = SpeechBubble(agent_id=speaker.id, text=d.dialogue,
                                                expires_tick=self.tick + BUBBLE_TICKS)
        if d.action is not DecisionAction.IDLE:
            rt.override, rt.override_until, rt.override_fresh = d.action, self.tick + OVERRIDE_TICKS, True

        # A boycott bulletin is a broadcast about the merchant, not a chat with them.
        listener = self.agents.get(s.partner_id) if s.partner_id and s.kind != "boycott" else None
        reply: str | None = None
        if listener is not None:
            self._adjust_trust(speaker, listener.id, d.trust_delta)
            self._adjust_trust(listener, speaker.id, d.trust_delta * 0.5)
            verb = "Accused" if s.kind == "betrayal" else "Told"
            self._remember(speaker, f'{stamp} · {verb} {listener.name.split()[0]}: "{d.dialogue}"', stamp=False)
            self._remember(listener, f'{stamp} · {speaker.name.split()[0]} said: "{d.dialogue}"', stamp=False)

            reaction = "warm" if d.trust_delta >= 0 else "cold"
            if s.kind == "betrayal":
                reaction = "defensive"
            elif d.action is DecisionAction.SPREAD_RUMOR and s.rumor_to_share:
                reaction = "rumor"
                self._propagate_rumor(speaker, listener)
            opts = LISTENER_REACTIONS[reaction]
            reply = opts[(self.tick + int(listener.id[1:])) % len(opts)]
            self.bubbles[listener.id] = SpeechBubble(agent_id=listener.id, text=reply,
                                                     expires_tick=self.tick + BUBBLE_TICKS - 10)
        else:
            topic = s.shock.value if s.shock else "the boycott" if s.kind == "boycott" else "news"
            self._remember(speaker, f'{stamp} · Reacted to {topic}: "{d.dialogue}"', stamp=False)

        self._seq += 1
        convo = Conversation(
            id=self._seq, tick=self.tick, day=c.day, hour=c.hour, minute=c.minute, kind=s.kind,
            speaker_id=speaker.id, speaker_name=speaker.name, speaker_role=speaker.role, speaker_mood=speaker.mood,
            listener_id=listener.id if listener else None, listener_name=listener.name if listener else None,
            listener_role=listener.role if listener else None, dialogue=d.dialogue, reply=reply,
            trust_delta=d.trust_delta, action=d.action, source=res.source,
        )
        self.conversations.append(convo)
        self._new_convos.append(convo)

        # The boycott bulletin always reaches the feed (it is the town-news announcement).
        text = d.social_post or (d.dialogue if s.kind == "boycott" else None)
        if text:
            kind = ("news" if s.kind == "boycott"
                    else "complaint" if d.action is DecisionAction.COMPLAIN
                    else "rumor" if d.action is DecisionAction.SPREAD_RUMOR
                    else "news" if speaker.role is AgentRole.JOURNALIST or s.kind == "shock"
                    else "chatter")
            self._post(speaker.id, speaker.name, speaker.role, text, kind, res.source)

    def _propagate_rumor(self, speaker: AgentState, listener: AgentState) -> None:
        known = listener.bdi.beliefs.active_rumors
        unknown = [r for r in speaker.bdi.beliefs.active_rumors if r not in known]
        if not unknown or self._trust(listener, speaker.id) < -0.3:
            return
        rid = unknown[-1]
        self._learn_rumor(listener, rid)
        r = self.rumors[rid]
        r.reach += 1
        r.hops.append(RumorHop(source=speaker.id, target=listener.id, tick=self.tick))
        if r.reach == RUMOR_HEADLINE_REACH:
            origin = self.agents.get(r.origin_id)
            text = r.text if len(r.text) <= 60 else r.text[:57] + "…"
            self._headline("rumor", f"WHISPERS GRIP ECHOVERSE: “{text}”",
                           f"{r.reach} residents now believe it, {len(r.hops)} retellings since "
                           f"{origin.name.split()[0] if origin else 'someone'} first heard it.",
                           r.subject_id)
        self._effect("rumor", listener.id, "💬 rumor")

    def _learn_rumor(self, a: AgentState, rid: str) -> None:
        """`a` now believes rumor `rid`; a damaging rumor costs its subject some of `a`'s trust."""
        a.bdi.beliefs.active_rumors.append(rid)
        r = self.rumors[rid]
        if r.negative and r.subject_id and r.subject_id != a.id and r.subject_id in self.agents:
            self._adjust_trust(a, r.subject_id, game_theory.RUMOR_TRUST_PENALTY)

    def _analyse_rumor(self, text: str) -> tuple[str | None, bool]:
        """Subject = the resident named earliest in the text (full name or a name part, case-sensitive)."""
        best: tuple[int, str] | None = None
        for a in sorted(self.agents.values(), key=lambda x: x.id):
            parts = [a.name] + [p for p in a.name.split() if len(p) >= 3 and p not in NAME_TITLES]
            for part in parts:
                m = re.search(rf"\b{re.escape(part)}\b", text)
                if m and (best is None or m.start() < best[0]):
                    best = (m.start(), a.id)
        return (best[1] if best else None), bool(NEGATIVE_RUMOR.search(text.lower()))

    # ══ God Mode ══════════════════════════════════════════════════════════════
    def apply_god_mode(self, ev: GodModeEvent) -> ActiveShock:
        labels = {
            ShockType.DROUGHT: "Drought: farm output -50%",
            ShockType.GOLD_RUSH: "Gold Rush: ore demand x3, mine wages x2",
            ShockType.TAX_HIKE: f"Tax hike to {min(0.9, (ev.magnitude or 25) / 100):.0%}",
            ShockType.STIMULUS: f"Stimulus: +{ev.magnitude or 50:.0f} coins each",
            ShockType.CUSTOM_RUMOR: f'Rumor: "{ev.message}"',
        }
        temporary = ev.type in (ShockType.DROUGHT, ShockType.GOLD_RUSH, ShockType.TAX_HIKE)
        shock = ActiveShock(
            type=ev.type,
            label=labels[ev.type],
            started_tick=self.tick,
            expires_tick=self.tick + SHOCK_TICKS if temporary else None,
        )
        if temporary:
            self.shocks = [s for s in self.shocks if s.type is not ev.type] + [shock]
        if ev.type is ShockType.TAX_HIKE:
            self._tax_override = min(0.9, (ev.magnitude or 25) / 100)
        if ev.type is ShockType.STIMULUS:
            amount = ev.magnitude or 50
            for a in self.agents.values():
                a.wallet += amount
                self._effect("coins", a.id, f"+{amount:.0f}c")
            self.economy.treasury -= amount * len(self.agents)

        reactors = self._shock_reactors(ev)
        if ev.type is ShockType.CUSTOM_RUMOR:
            rid = f"r{len(self.rumors) + 1}"
            origin = reactors[0]
            subject, negative = self._analyse_rumor(ev.message or "")
            self.rumors[rid] = Rumor(id=rid, text=ev.message or "", origin_id=origin.id, created_tick=self.tick,
                                     subject_id=subject, negative=negative)
            self._learn_rumor(origin, rid)
            self._remember(origin, f'A voice whispered: "{ev.message}"')
            self._effect("rumor", origin.id, "🤫 whisper")

        self._post("god", "The Heavens", None, shock.label, "system", "engine")
        self._mark("shock", shock.label)
        self._refresh_shocks()
        if self.ablation.cognition:
            for a in reactors:
                self._submit(self._situation(a, None, kind="shock", shock=ev.type, shock_message=ev.message),
                             smart=True)
        return shock

    def _shock_reactors(self, ev: GodModeEvent) -> list[AgentState]:
        agents = sorted(self.agents.values(), key=lambda a: a.id)
        if ev.type is ShockType.CUSTOM_RUMOR:
            target = self.agents.get(ev.target_agent_id or "")
            if target is None:
                target = next(a for a in agents if a.role is AgentRole.JOURNALIST)
            return [target]
        affected = {
            ShockType.DROUGHT: AgentRole.FARMER,
            ShockType.GOLD_RUSH: AgentRole.MINER,
            ShockType.TAX_HIKE: AgentRole.MERCHANT,
        }.get(ev.type)
        picks = [a for a in agents if a.role is AgentRole.JOURNALIST][:1]
        if affected is not None:
            picks += [a for a in agents if a.role is affected][:2]
        else:  # stimulus: the poorest two
            picks += sorted(agents, key=lambda a: a.wallet)[:2]
        return picks[:3]

    def _refresh_shocks(self) -> None:
        self.shocks = [s for s in self.shocks if s.expires_tick is None or s.expires_tick > self.tick]
        active = {s.type for s in self.shocks}
        e = self.economy
        e.productivity_mult[BREAD] = 0.5 if ShockType.DROUGHT in active else 1.0
        e.demand_mult[BREAD] = 1.2 if ShockType.DROUGHT in active else 1.0
        e.demand_mult[ResourceType.ORE] = 3.0 if ShockType.GOLD_RUSH in active else 1.0
        e.productivity_mult[ResourceType.ORE] = 1.5 if ShockType.GOLD_RUSH in active else 1.0
        e.wage_mult[AgentRole.MINER] = 2.0 if ShockType.GOLD_RUSH in active else 1.0
        if ShockType.TAX_HIKE in active and self._tax_override is not None:
            e.tax_rate = self._tax_override
        else:
            e.tax_rate, self._tax_override = self.base_tax, None

    # ══ Emergent trade boycotts ═══════════════════════════════════════════════
    def _update_boycotts(self) -> None:
        """Hourly: lift expired boycotts, then let the community judge each merchant."""
        for mid, b in list(self.boycotts.items()):
            if self.tick >= b.expires_tick:
                del self.boycotts[mid]
                self._boycott_grace[mid] = self.tick + BOYCOTT_GRACE_TICKS
                self._post("council", "Town Council", None,
                           f"The boycott of {b.merchant_name} is over. Trade resumes.", "system", "engine")
        villagers = [a for a in self.agents.values() if a.role is not AgentRole.MERCHANT]
        for m in sorted(self.agents.values(), key=lambda a: a.id):
            if m.role is not AgentRole.MERCHANT or m.id in self.boycotts:
                continue
            if self.tick < self._boycott_grace.get(m.id, 0):
                continue
            opinions = [v.bdi.beliefs.trust_scores[m.id] for v in villagers if m.id in v.bdi.beliefs.trust_scores]
            verdict = game_theory.boycott_verdict(opinions)
            if verdict.boycott:
                self._start_boycott(m, verdict)

    def _start_boycott(self, merchant: AgentState, verdict: game_theory.BoycottVerdict) -> None:
        b = Boycott(merchant_id=merchant.id, merchant_name=merchant.name, started_tick=self.tick,
                    expires_tick=self.tick + BOYCOTT_TICKS, avg_trust=verdict.avg_trust,
                    supporters=verdict.voters)
        self.boycotts[merchant.id] = b
        if self.cartel == merchant.id:
            self.cartel = None  # the coalition breaks the cartel's grip on the market
        first = merchant.name.split()[0]
        self._post("council", "Town Council", None,
                   f"TRADE BOYCOTT: {verdict.voters} villagers refuse to trade with {merchant.name} "
                   f"for {game_theory.BOYCOTT_HOURS}h (community trust {verdict.avg_trust:+.2f}).",
                   "system", "engine")
        self._mark("boycott", f"Boycott of {first} ({verdict.avg_trust:+.2f})")
        self._effect("boycott", merchant.id, "⛔ boycotted")
        self._headline("boycott", f"TOWN TURNS ITS BACK ON {merchant.name.upper()}",
                       f"{verdict.voters} villagers declare a {game_theory.BOYCOTT_HOURS}-hour trade boycott "
                       f"as trust in the merchant sinks to {verdict.avg_trust:+.2f}.", merchant.id)
        self._remember(merchant, f"The whole town is boycotting my stall (trust {verdict.avg_trust:+.2f}).")
        # Exactly one cognition request per boycott: the Herald's news bulletin.
        reporter = next((a for a in sorted(self.agents.values(), key=lambda a: a.id)
                         if a.role is AgentRole.JOURNALIST), None)
        if reporter is not None and self.ablation.cognition:
            self._submit(self._situation(
                reporter, merchant, kind="boycott",
                grievance=f"{verdict.voters} villagers distrust {merchant.name} "
                          f"(average trust {verdict.avg_trust:+.2f}) after repeated market betrayals.",
            ))

    # ══ The EchoVerse Gazette ═════════════════════════════════════════════════
    def _headline(self, kind: str, headline: str, dek: str, subject: str | None = None) -> None:
        c = self.clock
        self._seq += 1
        h = Headline(id=self._seq, tick=self.tick, day=c.day, hour=c.hour, minute=c.minute,
                     kind=kind, headline=headline[:120], dek=dek[:240], subject_id=subject)  # type: ignore[arg-type]
        self.headlines.append(h)
        self._new_headlines.append(h)

    def _check_inflation(self) -> None:
        e = self.economy
        ratio = e.prices[BREAD] / e.base_prices[BREAD]
        if not self._inflation_alert and ratio >= INFLATION_ALERT:
            self._inflation_alert = True
            self._headline("inflation", f"BREAD SOARS {100 * (ratio - 1):.0f}% ABOVE NORMAL",
                           f"A loaf now costs {e.prices[BREAD]:.2f}c (normal {e.base_prices[BREAD]:.2f}c). "
                           f"Supply {e.supply[BREAD]:.0f} against demand {e.demand(BREAD):.0f}.")
        elif self._inflation_alert and ratio < INFLATION_REARM:
            self._inflation_alert = False

    # ══ Sandbox tuning (God Mode) ═════════════════════════════════════════════
    def apply_sandbox(self, cmd: SandboxCommand) -> SandboxAck:
        """Live policy levers. Money moves only through `Economy.grant`."""
        applied: list[str] = []
        e = self.economy
        if cmd.tax_rate is not None:
            self.base_tax = round(cmd.tax_rate, 4)
            applied.append(f"Base tax set to {self.base_tax:.0%}")
        if cmd.bread_base_price is not None:
            e.base_prices[BREAD] = round(cmd.bread_base_price, 2)
            applied.append(f"Base bread price set to {e.base_prices[BREAD]:.2f}c")
        wallet = None
        if cmd.grant is not None:
            a = self.agents.get(cmd.grant.agent_id)
            if a is None:
                raise KeyError(cmd.grant.agent_id)
            moved = e.grant(cmd.grant.amount, a.wallet)
            a.wallet += moved  # exactly mirrors the treasury side (no re-rounding)
            wallet = round(a.wallet, 2)
            first = a.name.split()[0]
            if moved >= 0:
                applied.append(f"Stimulus: +{moved:.0f}c to {first}")
                self._effect("coins", a.id, f"+{moved:.0f}c")
                self._remember(a, f"Received {moved:.0f}c from the treasury.")
            else:
                applied.append(f"Fine: {moved:.0f}c from {first}")
                self._effect("spend", a.id, f"{moved:.0f}c")
                self._remember(a, f"Fined {-moved:.0f}c by the council.")
        self._refresh_shocks()  # apply the new base tax immediately (unless a TAX_HIKE overrides it)
        for line in applied:
            self._post("council", "Town Council", None, f"Sandbox: {line}.", "system", "engine")
        self._mark("sandbox", "; ".join(applied))
        return SandboxAck(applied=applied, tax_rate=e.tax_rate, base_tax_rate=self.base_tax,
                          bread_base_price=e.base_prices[BREAD], treasury=round(e.treasury, 2), wallet=wallet)

    # ══ Visitor residents ("Enter EchoVerse") ═════════════════════════════════
    def visitor_ids(self) -> list[str]:
        """Active custom residents, oldest first (ids encode arrival order)."""
        return sorted((i for i in self.agents if i.startswith(VISITOR_PREFIX)), key=lambda i: int(i[1:]))

    def _money_reference(self) -> float:
        """The money supply prices are calibrated to: the founders' purses plus one standard
        purse per visitor, so treasury-funded newcomers don't read as inflation. With no
        visitors this is exactly `_reference_wallets` (the default trajectory is unchanged)."""
        visitors = sum(1 for i in self.agents if i.startswith(VISITOR_PREFIX))
        return self._reference_wallets + VISITOR_WALLET * visitors

    def spawn_visitor(self, name: str, role: AgentRole) -> tuple[AgentState, str | None]:
        """A visitor moves in. Runs between ticks (never inside `step`). At most
        `MAX_VISITORS` custom residents live at once: the oldest moves out first, and the
        16 founders are never touched. Placement and vitals come from `zlib.crc32` of the
        new id, so spawning takes no draws from the world RNG. Returns (agent, recycled id)."""
        recycled: str | None = None
        active = self.visitor_ids()
        if len(active) >= MAX_VISITORS:
            recycled = active[0]
            self._retire_visitor(recycled)

        self._visitor_seq += 1
        aid = f"{VISITOR_PREFIX}{self._visitor_seq:02d}"
        h = zlib.crc32(aid.encode())
        clean = self._unique_name(
            sanitize_visitor_name(name) or VISITOR_FALLBACK_NAMES[h % len(VISITOR_FALLBACK_NAMES)])
        home = _pick_tile(self.grid.zone_tiles(ZoneName.RESIDENTIAL), h,
                          taken={a.home for a in self.agents.values()})
        zone_tiles = self.grid.zone_tiles(WORK_ZONE[role])
        # Founders work on the even checkerboard squares; newcomers take the odd ones.
        work = _pick_tile([t for t in zone_tiles if (t[0] + t[1]) % 2 == 1] or zone_tiles, h >> 8,
                          taken={a.work for a in self.agents.values()})
        seed = ResidentSeed(aid, clean, role, VISITOR_TEMPERAMENT, VISITOR_TRAITS,
                            f"A newcomer who just moved to EchoVerse to work as a {role.value}.",
                            0.0, 1, VISITOR_SCHEDULE.get(role, DAY), VISITOR_GREED)
        agent = self._spawn(seed, home, work, vitals=(40.0 + h % 15, 80.0 + (h >> 4) % 15))
        moved = self.economy.grant(VISITOR_WALLET, agent.wallet)
        agent.wallet += moved  # exactly mirrors the treasury side (no re-rounding)
        self._deliberate_now(agent, "no_intention")  # head to work / home / bed per the hour, right away

        self._remember(agent, f"Moved into EchoVerse as a {role.value}, with {moved:.0f}c from the treasury.")
        self._post("council", "Town Council", None,
                   f"Welcome to EchoVerse, {clean}, our newest {role.value}!", "system", "engine")
        return agent, recycled

    def _retire_visitor(self, aid: str) -> None:
        """Move a custom resident out: their wallet returns to the treasury and every
        reference to them (trust, hoarder memory, trade history, boycott) is dropped."""
        if not aid.startswith(VISITOR_PREFIX):
            raise ValueError(f"founding resident {aid!r} can't be recycled")
        a = self.agents.pop(aid)
        del self.rt[aid]
        estate = self.economy.absorb_estate(a.wallet)
        for other_id, other in self.agents.items():
            beliefs = other.bdi.beliefs
            beliefs.trust_scores.pop(aid, None)
            if aid in beliefs.known_hoarders:
                beliefs.known_hoarders.remove(aid)
            self.rt[other_id].hoarder_seen.pop(aid, None)  # keep in step with known_hoarders
        self.trade_memory = {k: v for k, v in self.trade_memory.items() if aid not in k}
        self.bubbles.pop(aid, None)
        self.boycotts.pop(aid, None)
        self._boycott_grace.pop(aid, None)
        if self.cartel == aid:
            self.cartel = None
        self._adjacent = {pair for pair in self._adjacent if aid not in pair}
        self._post("council", "Town Council", None,
                   f"{a.name} has moved out of EchoVerse; their {estate:.0f}c returns to the treasury.",
                   "system", "engine")

    def _unique_name(self, name: str) -> str:
        """Append a number when the name is taken, so rumors and the feed stay unambiguous."""
        taken = {a.name.casefold() for a in self.agents.values()}
        candidate, n = name, 1
        while candidate.casefold() in taken:
            n += 1
            suffix = f" {n}"
            candidate = name[:VISITOR_NAME_MAX - len(suffix)].rstrip() + suffix
        return candidate

    # ── Visitor nudges ───────────────────────────────────────────────────────
    def nudge_cooldown(self, agent_id: str, action: NudgeAction) -> int:
        """Game ticks until this resident can be nudged this way again (0 = now)."""
        last = self._nudged.get((agent_id, action))
        return 0 if last is None else max(0, last + NUDGE_COOLDOWN_TICKS - self.tick)

    def nudge(self, agent_id: str, action: NudgeAction) -> NudgeAck:
        """Runs between ticks. Raises KeyError for an unknown resident. Never calls cognition
        and takes no RNG draws; money moves only through `Economy.grant`."""
        a = self.agents[agent_id]
        target: str | None = None
        amount = 0.0
        if action == "market":
            applied, message = self._nudge_market(a)
        elif action == "rumor":
            applied, message, target = self._nudge_rumor(a)
        else:
            applied, message, amount = self._nudge_stimulus(a)
        if applied:
            self._nudged[(agent_id, action)] = self.tick
        return NudgeAck(agent_id=a.id, action=action, applied=applied, message=message, target_id=target,
                        amount=amount, wallet=round(a.wallet, 2), treasury=round(self.economy.treasury, 2),
                        agent=a.model_copy(deep=True))

    def _nudge_market(self, a: AgentState) -> tuple[bool, str]:
        first = a.name.split()[0]
        ctx = self._context(a, self.clock.hour)
        if ctx.sleep_window:
            return False, f"{first} is asleep until morning."
        if not ctx.can_shop:
            if a.wallet < ctx.bread_price:
                return False, f"{first} can't afford bread right now ({ctx.bread_price:.2f}c a loaf)."
            return False, f"{first} just came back from the stalls. Try again in a moment."
        rt = self.rt[a.id]
        rt.nudge_until = self.tick + NUDGE_TICKS
        if self.tick < rt.talk_until or self.tick < rt.busy_until:
            rt.nudge_fresh = True  # mid-conversation / mid-bite: BDI weighs it as soon as they're free
        else:
            self._deliberate_now(a, "visitor_nudge")  # BDI re-decides now; the Inspector updates at once
        self.bubbles[a.id] = SpeechBubble(agent_id=a.id, text="Off to the market!",
                                          expires_tick=self.tick + BUBBLE_TICKS)
        self._remember(a, "A visitor suggested a trip to the market.")
        return True, f"{first} is heading to the Market."

    def _nudge_rumor(self, a: AgentState) -> tuple[bool, str, str | None]:
        first = a.name.split()[0]
        if a.activity is Activity.SLEEPING:
            return False, f"{first} is asleep and can't whisper to anyone.", None
        near = [(math.hypot(a.x - b.x, a.y - b.y), b.id, b) for b in self.agents.values()
                if b.id != a.id and b.activity is not Activity.SLEEPING]
        near = [n for n in near if n[0] <= NUDGE_SOCIAL_RADIUS]
        if not near:
            return False, f"Nobody is close enough to {first} to whisper to.", None
        listener = min(near, key=lambda n: (n[0], n[1]))[2]
        other = listener.name.split()[0]
        if self._trust(listener, a.id) < -0.3:  # same refusal rule as `_propagate_rumor`
            return False, f"{other} doesn't trust {first} enough to listen.", listener.id
        known = set(listener.bdi.beliefs.active_rumors)
        if not [r for r in a.bdi.beliefs.active_rumors if r not in known] and not self._pick_gossip(a, known):
            return False, f"{first} has nothing new to tell {other}.", listener.id
        self._propagate_rumor(a, listener)  # the existing cascade: reach, hops, headline, trust penalty
        rid = listener.bdi.beliefs.active_rumors[-1]
        text = self.rumors[rid].text
        self._remember(a, f'Whispered to {other}: "{text}"')
        self._remember(listener, f'{first} whispered: "{text}"')
        self.bubbles[a.id] = SpeechBubble(agent_id=a.id, text="Psst… did you hear?",
                                          expires_tick=self.tick + BUBBLE_TICKS)
        opts = LISTENER_REACTIONS["rumor"]
        self.bubbles[listener.id] = SpeechBubble(agent_id=listener.id,
                                                 text=opts[(self.tick + int(listener.id[1:])) % len(opts)],
                                                 expires_tick=self.tick + BUBBLE_TICKS - 10)
        return True, f"{first} whispered a rumor to {other}.", listener.id

    def _pick_gossip(self, a: AgentState, listener_knows: set[str]) -> bool:
        """Give `a` a harmless town rumor the listener hasn't heard (created once per text).
        Deterministic: the starting pick is crc32 of (speaker, tick). False if none is left."""
        by_text = {r.text: r.id for r in self.rumors.values() if r.text in TOWN_GOSSIP}
        start = zlib.crc32(f"{a.id}:{self.tick}".encode()) % len(TOWN_GOSSIP)
        for k in range(len(TOWN_GOSSIP)):
            text = TOWN_GOSSIP[(start + k) % len(TOWN_GOSSIP)]
            rid = by_text.get(text)
            if rid is not None and rid in listener_knows:
                continue
            if rid is None:
                rid = f"r{len(self.rumors) + 1}"
                self.rumors[rid] = Rumor(id=rid, text=text, origin_id=a.id, created_tick=self.tick)
            if rid not in a.bdi.beliefs.active_rumors:
                self._learn_rumor(a, rid)  # last-learned: `_propagate_rumor` shares exactly this one
            else:  # already known: move it to the end so it is the one passed on
                a.bdi.beliefs.active_rumors.remove(rid)
                a.bdi.beliefs.active_rumors.append(rid)
            return True
        return False

    def _nudge_stimulus(self, a: AgentState) -> tuple[bool, str, float]:
        first = a.name.split()[0]
        amount = min(NUDGE_STIMULUS, max(0.0, self.economy.treasury))  # never overdraws the treasury
        if amount <= 0:
            return False, "The town treasury is empty.", 0.0
        moved = self.economy.grant(amount, a.wallet)
        a.wallet += moved  # exactly mirrors the treasury side (no re-rounding)
        self._effect("coins", a.id, f"+{moved:.0f}c")
        self._remember(a, f"Received {moved:.0f}c from the treasury, thanks to a visitor.")
        return True, f"{first} received {moved:.0f}c from the treasury.", moved

    # ══ Time travel ═══════════════════════════════════════════════════════════
    def _mark(self, kind: str, label: str) -> None:
        c = self.clock
        self.timeline.mark(TimelineMarker(tick=self.tick, day=c.day, hour=c.hour, kind=kind,  # type: ignore[arg-type]
                                          label=label[:120]))

    def _mean_trust(self) -> float:
        vals = [t for a in self.agents.values() for t in a.bdi.beliefs.trust_scores.values()]
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    def _capture(self) -> Checkpoint:
        """Everything needed to resume this exact moment (see `engine/history.py`)."""
        c = self.clock
        frame = HistoryFrame(
            tick=self.tick, day=c.day, hour=c.hour,
            bread_price=round(self.economy.prices[BREAD], 3), gdp=round(self.economy.gdp_24h, 2),
            gini=self.history[-1].gini if self.history else 0.0,
            mean_trust=self._mean_trust(), boycotts=len(self.boycotts),
        )
        state = {
            "agents": {k: a.model_copy(deep=True) for k, a in self.agents.items()},
            "rt": copy.deepcopy(self.rt),
            "economy": copy.deepcopy(self.economy),
            "rng": self.rng.getstate(),
            "trade_rng": self.trade_rng.getstate(),
            "trade_memory": {k: deque(v, maxlen=v.maxlen) for k, v in self.trade_memory.items()},
            # Immutable log entries are shared by reference.
            "history": tuple(self.history),
            "posts": tuple(self.posts),
            "conversations": tuple(self.conversations),
            "trades": tuple(self.trades),
            "bubbles": dict(self.bubbles),
            "rumors": {k: r.model_copy(deep=True) for k, r in self.rumors.items()},
            "shocks": tuple(self.shocks),
            "boycotts": dict(self.boycotts),
            "boycott_grace": dict(self._boycott_grace),
            "cartel": self.cartel,
            "base_tax": self.base_tax,
            "headlines": tuple(self.headlines),
            "inflation_alert": self._inflation_alert,
            "seq": self._seq,
            "tax_override": self._tax_override,
            "adjacent": frozenset(self._adjacent),
            "cognition": self.gatekeeper.export_state(),
            "stats": copy.deepcopy(self.stats),
        }
        return Checkpoint(tick=self.tick, frame=frame, state=state)

    def restore(self, tick: int) -> int | None:
        """Fork reality from the checkpoint at `tick`. Returns the number of
        future checkpoints discarded, or None if there is no such checkpoint."""
        cp = self.timeline.get(tick)
        if cp is None:
            return None
        st = cp.state
        self.tick = cp.tick
        self.agents = {k: a.model_copy(deep=True) for k, a in st["agents"].items()}
        self.rt = copy.deepcopy(st["rt"])
        self.economy = copy.deepcopy(st["economy"])
        self.rng.setstate(st["rng"])
        self.trade_rng.setstate(st["trade_rng"])
        self.trade_memory = {k: deque(v, maxlen=v.maxlen) for k, v in st["trade_memory"].items()}
        self.history = deque(st["history"], maxlen=MAX_HISTORY)
        self.posts = deque(st["posts"], maxlen=MAX_POSTS)
        self.conversations = deque(st["conversations"], maxlen=MAX_LOG)
        self.trades = deque(st["trades"], maxlen=MAX_LOG)
        self.bubbles = dict(st["bubbles"])
        self.rumors = {k: r.model_copy(deep=True) for k, r in st["rumors"].items()}
        self.shocks = list(st["shocks"])
        self.boycotts = dict(st["boycotts"])
        self._boycott_grace = dict(st["boycott_grace"])
        self.cartel = st["cartel"]
        self.base_tax = st["base_tax"]
        self.headlines = deque(st["headlines"], maxlen=MAX_HEADLINES)
        self._inflation_alert = st["inflation_alert"]
        self._seq = st["seq"]
        self._tax_override = st["tax_override"]
        self._adjacent = set(st["adjacent"])
        self._nudged = {}  # nudge cooldowns are about the visitor's clicks, not world state
        self._drain_pending()
        # Rebase the checkpoint's cooldown ages onto "now" and restore pending decisions,
        # so the replay is bit-for-bit identical to the original timeline (mock brain).
        self.gatekeeper.import_state(st["cognition"])
        self.stats = copy.deepcopy(st["stats"])
        dropped = self.timeline.truncate_after(cp.tick)
        c = self.clock
        self._mark("fork", f"Forked from Day {c.day} {c.hour:02d}:00")
        self.paused = False
        return dropped

    def history_timeline(self) -> HistoryTimeline:
        return self.timeline.to_schema(self.tick)

    def snapshot_at(self, tick: int) -> WorldSnapshot | None:
        """A read-only view of a past checkpoint (for scrubbing)."""
        cp = self.timeline.get(tick)
        if cp is None:
            return None
        st = cp.state
        return self._build_snapshot(
            tick=cp.tick, paused=True, agents=st["agents"].values(), economy=st["economy"],
            history=st["history"], posts=st["posts"], conversations=st["conversations"], trades=st["trades"],
            bubbles=st["bubbles"].values(), rumors=st["rumors"].values(), shocks=st["shocks"],
            boycotts=st["boycotts"].values(), headlines=st["headlines"],
        )

    # ══ X-Ray: classical internals of one agent ═══════════════════════════════
    def xray(self, agent_id: str) -> XRayView | None:
        """The agent's live A* route plus a re-plan trace from where it stands now
        (explored + frontier tiles), and its current BDI option utilities. Read-only."""
        a = self.agents.get(agent_id)
        if a is None:
            return None
        rt = self.rt[agent_id]
        here = (round(a.x), round(a.y))
        moving = rt.goal is not None and bool(rt.path)
        trace = self.grid.astar_trace(here, rt.goal) if moving and rt.goal else SearchTrace([], [], [])
        path = [here, *rt.path] if moving else []
        return XRayView(
            agent_id=a.id, tick=self.tick, position=(round(a.x, 3), round(a.y, 3)),
            goal=rt.goal if moving else None, path=path, explored=trace.explored, frontier=trace.frontier,
            path_cost=round(self.grid.path_cost(path), 2) if path else 0.0,
            intention=a.bdi.intention.model_copy() if a.bdi.intention else None,
            utilities={g: round(u, 3) for g, u in
                       bdi.option_utilities(a, a.bdi.desires, self._context(a, self.clock.hour)).items()},
        )

    # ══ Explainability: BDI decision trace ════════════════════════════════════
    def trace(self, agent_id: str) -> BDITrace | None:
        """Why this resident is doing what they're doing (read-only)."""
        a = self.agents.get(agent_id)
        if a is None:
            return None
        rt = self.rt[agent_id]
        mind = a.bdi
        ctx = self._context(a, self.clock.hour)
        nudged = bdi.option_utilities(a, mind.desires, ctx)
        plain = bdi.option_utilities(a, mind.desires, bdi.Context(**{**{
            f: getattr(ctx, f) for f in ctx.__slots__}, "override": None, "nudge_market": False}))
        chosen = mind.intention.goal if mind.intention else None
        actual = self.economy.prices[BREAD]
        err = mind.beliefs.perceived_bread_price - actual
        candidates = [
            PlanCandidate(goal=g, utility=round(u, 3), nudged=u > plain[g] + 1e-9,
                          plan=["eat"] if g is bdi.G.EAT and ctx.has_bread else list(bdi.PLANS[g]),
                          selected=g is chosen)
            for g, u in sorted(nudged.items(), key=lambda kv: (-kv[1], list(bdi.G).index(kv[0])))
        ]
        return BDITrace(
            agent_id=a.id, name=a.name, tick=self.tick,
            beliefs=mind.beliefs.model_copy(deep=True),
            actual_bread_price=round(actual, 4), belief_error=round(err, 4),
            belief_error_pct=round(100 * err / actual, 2) if actual else 0.0,
            desires=mind.desires.model_copy(),
            context=TraceContext(sleep_window=ctx.sleep_window, on_shift=ctx.on_shift, leisure=ctx.leisure,
                                 has_bread=ctx.has_bread, can_shop=ctx.can_shop, override=ctx.override),
            candidates=candidates,
            intention=mind.intention.model_copy(deep=True) if mind.intention else None,
            reconsider_now=bdi.reconsider_reason(mind.intention, mind.desires, hour_changed=False,
                                                 override_changed=rt.override_fresh),
            last_reconsideration=rt.last_reason, last_reconsideration_tick=rt.last_reason_tick,
            recent_decisions=list(rt.decisions),
        )

    def metrics(self) -> ScientificMetrics:
        st, m = self.stats, self.gatekeeper.meter()
        wanted_live = m.llm_calls_count + m.gated_by_budget + m.gated_by_inflight
        r = lambda v: None if v is None else round(v, 6)  # noqa: E731
        return ScientificMetrics(
            tick=self.tick, agent_ticks=st.agent_ticks, cognition_requests=st.cognition_requests,
            r_avoid=r(st.r_avoid), live_calls=m.llm_calls_count,
            fallback_rate=(round((m.gated_by_budget + m.gated_by_inflight + m.llm_errors) / wanted_live, 6)
                           if m.effective_mode == "gemini" and wanted_live else None),
            intention_nudge_rate=r(st.intention_nudge_rate),
            intention_completion_rate=r(st.intention_completion_rate),
            mean_belief_error=r(st.mean_belief_error),
            food_deprivation_rate=r(st.food_deprivation_rate),
            trade_success_rate=r(st.trade_success_rate),
            deliberations=st.deliberations,
            reconsider_reasons=dict(sorted(st.reconsider_reasons.items())),
        )

    # ══ Guided scenarios ══════════════════════════════════════════════════════
    def run_scenario(self, name: str) -> ScenarioAck:
        if name == "bread_cartel":
            m = self.agents["a09"]  # Cyrus Vantablack, the town's biggest stall
            m.personality.greed = 0.98
            self.cartel = m.id
            self._remember(m, "Cornered the bread market. Every customer pays extra now.")
            self._post("council", "Town Council", None,
                       f"{m.name} has bought out the bread supply: his stall is the only one selling.",
                       "system", "engine")
            self.apply_god_mode(GodModeEvent(
                type=ShockType.CUSTOM_RUMOR, target_agent_id="a04",
                message=f"{m.name} is hoarding bread and gouging every customer.",
            ))
            # The town's other gossips overhear it too, so the story saturates the village quickly.
            rid = next(reversed(self.rumors))
            for gossip in ("a14", "a16"):  # Wes Marlow (guard), Felix Moreau (Herald gossip column)
                g = self.agents[gossip]
                if rid not in g.bdi.beliefs.active_rumors:
                    self._learn_rumor(g, rid)
                    self.rumors[rid].reach += 1
                    self.rumors[rid].hops.append(RumorHop(source="a04", target=gossip, tick=self.tick))
                    self._effect("rumor", gossip, "💬 overheard")
            return ScenarioAck(
                name="bread_cartel", title="The Bread Cartel & Boycott", focus_agent_id=m.id,
                started_tick=self.tick,
                steps=[
                    f"{m.name.split()[0]} corners the bread market (rivals can't sell) and his greed is set to 0.98,"
                    " so he DEFECTs in most trades.",
                    "A hoarding rumor about him reaches the town's three gossips (Pip, Wes, Felix).",
                    "Each betrayal (−0.25) and each new rumor holder (−0.12) lowers trust in him.",
                    "When ≥3 villagers average below −0.18, the town declares a Trade Boycott.",
                ],
            )
        if name == "drought_fork":
            fork = max((t for t in self.timeline.ticks if t <= self.tick), default=None)
            self.apply_god_mode(GodModeEvent(type=ShockType.DROUGHT))
            return ScenarioAck(
                name="drought_fork", title="Drought Shock & Time-Travel Fork", started_tick=self.tick,
                fork_tick=fork,
                steps=[
                    "A drought halves farm output for two game days. Watch bread prices surge.",
                    "Then scrub back to the hour before the drought and Resume From Here.",
                    "In the forked timeline, send a Stimulus instead and compare.",
                ],
            )
        raise ValueError(f"unknown scenario {name!r}")

    # ══ Social network analytics ══════════════════════════════════════════════
    def network(self, tick: int | None = None) -> TrustNetwork | None:
        """The live trust graph, or the graph as it stood at a past checkpoint."""
        if tick is None:
            return network.build_network(list(self.agents.values()), list(self.rumors.values()),
                                         set(self.boycotts), self.tick)
        cp = self.timeline.get(tick)
        if cp is None:
            return None
        st = cp.state
        return network.build_network(list(st["agents"].values()), list(st["rumors"].values()),
                                     set(st["boycotts"]), cp.tick)

    # ══ Helpers ═══════════════════════════════════════════════════════════════
    def _remember(self, a: AgentState, text: str, *, stamp: bool = True) -> None:
        if stamp:
            c = self.clock
            text = f"D{c.day} {c.hour:02d}:{c.minute:02d} · {text}"
        a.memories.append(text)
        del a.memories[:-MAX_MEMORIES]

    def _effect(self, kind: str, agent_id: str, label: str) -> None:
        if len(self._effects) < MAX_EFFECTS_PER_FRAME * 4:  # bounded if nobody drains
            self._effects.append(Effect(kind=kind, agent_id=agent_id, label=label))  # type: ignore[arg-type]

    def _post(self, author_id: str, name: str, role: AgentRole | None, content: str,
              kind: str, source: str) -> None:
        recent = list(self.posts)[-40:]
        if any(p.author_id == author_id and p.content == content for p in recent):
            return  # no copy-paste spam in the feed
        self._seq += 1
        c = self.clock
        post = SocialPost(id=self._seq, tick=self.tick, day=c.day, hour=c.hour, minute=c.minute,
                          author_id=author_id, author_name=name, author_role=role, content=content,
                          kind=kind, source=source)  # type: ignore[arg-type]
        self.posts.append(post)
        self._new_posts.append(post)

    def _market_point(self) -> MarketPoint:
        c = self.clock
        return self.economy.point(self.tick, c.day, c.hour, [a.wallet for a in self.agents.values()])

    # ══ Views & streaming ═════════════════════════════════════════════════════
    def snapshot(self) -> WorldSnapshot:
        return self._build_snapshot(
            tick=self.tick, paused=self.paused, agents=self.agents.values(), economy=self.economy,
            history=self.history, posts=self.posts, conversations=self.conversations, trades=self.trades,
            bubbles=self.bubbles.values(), rumors=self.rumors.values(), shocks=self.shocks,
            boycotts=self.boycotts.values(), headlines=self.headlines,
        )

    def _build_snapshot(self, *, tick: int, paused: bool, agents: Iterable[AgentState], economy: Economy,
                        history: Iterable[MarketPoint], posts: Iterable[SocialPost],
                        conversations: Iterable[Conversation], trades: Iterable[TradeEvent],
                        bubbles: Iterable[SpeechBubble], rumors: Iterable[Rumor],
                        shocks: Iterable[ActiveShock], boycotts: Iterable[Boycott],
                        headlines: Iterable[Headline]) -> WorldSnapshot:
        return WorldSnapshot(
            clock=clock_at(tick),
            paused=paused,
            speed=self.speed,
            agents=[a.model_copy(deep=True) for a in agents],
            market=economy.to_schema(),
            history=list(history),
            posts=list(posts)[-60:],
            conversations=list(conversations)[-60:],
            trades=list(trades)[-60:],
            bubbles=list(bubbles),
            rumors=[r.model_copy(deep=True) for r in rumors],
            active_shocks=list(shocks),
            boycotts=list(boycotts),
            headlines=list(headlines)[-10:],
            cognition=self.gatekeeper.meter(),
        )

    def _drain_pending(self) -> None:
        self._new_points, self._new_posts, self._new_convos, self._new_trades, self._effects = [], [], [], [], []
        self._new_headlines = []

    def delta(self) -> WorldDelta:
        d = WorldDelta(
            clock=self.clock,
            paused=self.paused,
            speed=self.speed,
            agents=[
                AgentFrame(id=a.id, x=round(a.x, 3), y=round(a.y, 3), activity=a.activity,
                           hunger=round(a.hunger, 1), energy=round(a.energy, 1),
                           wallet=round(a.wallet, 2), mood=a.mood,
                           intention=a.bdi.intention.goal if a.bdi.intention else None)
                for a in self.agents.values()
            ],
            market=self.economy.to_schema(),
            new_points=self._new_points,
            new_posts=self._new_posts,
            new_conversations=self._new_convos,
            new_trades=self._new_trades,
            new_headlines=self._new_headlines,
            effects=self._effects[-MAX_EFFECTS_PER_FRAME:],
            bubbles=list(self.bubbles.values()),
            rumors=list(self.rumors.values()),
            active_shocks=list(self.shocks),
            boycotts=list(self.boycotts.values()),
            cognition=self.gatekeeper.meter(),
        )
        self._drain_pending()
        return d

    def subscribe(self) -> asyncio.Queue[tuple[str, str]]:
        q: asyncio.Queue[tuple[str, str]] = asyncio.Queue(maxsize=64)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[tuple[str, str]]) -> None:
        self._subscribers.discard(q)

    def _broadcast(self, event: str, data: str) -> None:
        for q in list(self._subscribers):
            if q.full():  # slow client: drop its backlog and resync with a snapshot
                while not q.empty():
                    q.get_nowait()
                q.put_nowait(("snapshot", self.snapshot().model_dump_json()))
            q.put_nowait((event, data))

    def close_streams(self) -> None:
        """Tell every SSE client this world is gone (evicted/expired); they reconnect to a fresh one."""
        for q in list(self._subscribers):
            while not q.empty():
                q.get_nowait()
            q.put_nowait(("close", ""))

    def broadcast_snapshot(self) -> None:
        self._drain_pending()
        self._broadcast("snapshot", self.snapshot().model_dump_json())

    def broadcast_delta(self) -> None:
        self._broadcast("delta", self.delta().model_dump_json())


_NAME_JUNK = re.compile(r"[^\w '.\-]+")


def sanitize_visitor_name(raw: str) -> str:
    """Letters, digits, spaces and ' . - only; whitespace collapsed; at most 20 characters.
    Returns "" when nothing usable is left (the caller falls back to a town name)."""
    text = _NAME_JUNK.sub(" ", raw.replace("_", " "))
    text = re.sub(r"\s+", " ", text).strip(" '.-")
    return text[:VISITOR_NAME_MAX].rstrip(" '.-")


def _pick_tile(tiles: list[Tile], h: int, *, taken: set[Tile]) -> Tile:
    free = [t for t in tiles if t not in taken] or tiles
    return free[h % len(free)]


def _clamp(v: float) -> float:
    return round(max(-1.0, min(1.0, v)), 3)
