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
  proximity encounters, betrayals, and God Mode shocks. Its answers are intents
  that nudge deliberation — never coordinates or money.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import math
import random
from collections import deque
from dataclasses import dataclass, field

from app.brain.gatekeeper import CognitiveGatekeeper
from app.brain.situation import CognitionResult, Situation
from app.engine import bdi, game_theory
from app.engine.economy import BREAD, TICKS_PER_HOUR, Economy
from app.engine.map_grid import HOMES, MapGrid, Tile
from app.engine.residents import RESIDENTS, ResidentSeed, Schedule
from app.schemas.world import (
    Activity,
    ActiveShock,
    AgentFrame,
    AgentRole,
    AgentState,
    BDIState,
    Beliefs,
    Clock,
    Conversation,
    DecisionAction,
    Desires,
    Effect,
    GodModeEvent,
    MarketPoint,
    Move,
    Personality,
    ResourceType,
    Rumor,
    ShockType,
    SocialPost,
    SpeechBubble,
    TradeEvent,
    TradeOutcome,
    WorldDelta,
    WorldSnapshot,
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

WORK_ZONE: dict[AgentRole, ZoneName] = {
    AgentRole.FARMER: ZoneName.FARM,
    AgentRole.MINER: ZoneName.MINE,
    AgentRole.MERCHANT: ZoneName.MARKET,
    AgentRole.GUARD: ZoneName.TOWN_SQUARE,
    AgentRole.JOURNALIST: ZoneName.TOWN_SQUARE,
}

LISTENER_REACTIONS = {
    "warm": ("Ha, true!", "Agreed!", "Good to hear.", "You're right."),
    "cold": ("Hmph.", "If you say so...", "Whatever.", "Not convinced."),
    "rumor": ("No way!", "Really?!", "I must tell someone...", "Is that true?"),
    "defensive": ("That's business.", "Prove it!", "Prices are prices.", "Sore loser."),
}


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
    talk_until: int = 0
    busy_until: int = 0
    trade_retry_at: int = 0
    leisure_spot: Tile | None = None
    earned: float = 0.0
    hoarder_seen: dict[str, int] = field(default_factory=dict)


class WorldEngine:
    def __init__(
        self,
        gatekeeper: CognitiveGatekeeper,
        seed: int = 42,
        tick_interval_ms: int = 150,
        warmup_ticks: int = 24 * TICKS_PER_HOUR,
    ) -> None:
        self.gatekeeper = gatekeeper
        self.seed = seed
        self.warmup_ticks = warmup_ticks - warmup_ticks % TICKS_PER_HOUR
        self._warming = False
        self.tick_interval = tick_interval_ms / 1000.0
        self.grid = MapGrid()
        self.paused = False
        self.speed = 1.0
        self._subscribers: set[asyncio.Queue[tuple[str, str]]] = set()
        self._task: asyncio.Task[None] | None = None
        self.reset()

    # ══ Lifecycle ═════════════════════════════════════════════════════════════
    def reset(self) -> None:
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
        self._seq = 0
        self._tax_override: float | None = None
        self._adjacent: set[tuple[str, str]] = set()
        self._new_posts: list[SocialPost] = []
        self._new_convos: list[Conversation] = []
        self._new_trades: list[TradeEvent] = []
        self._new_points: list[MarketPoint] = []
        self._effects: list[Effect] = []
        self.gatekeeper.reset_cooldowns()

        work_slots = self._allocate_work_tiles()
        for seed, home in zip(RESIDENTS, HOMES, strict=True):
            self._spawn(seed, home, work_slots[seed.id])
        self._reference_wallets = sum(a.wallet for a in self.agents.values())
        self.economy.set_money_factor(self._reference_wallets, self._reference_wallets)
        if self.warmup_ticks:
            self._warm_up()
        self.history.append(self._market_point())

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

    def _spawn(self, s: ResidentSeed, home: Tile, work: Tile) -> None:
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
            hunger=round(self.rng.uniform(45, 68), 2),
            energy=round(self.rng.uniform(70, 95), 2),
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
            if not self.paused:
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
        m = START_MINUTE + self.tick
        return Clock(tick=self.tick, day=1 + m // 1440, hour=(m // 60) % 24, minute=m % 60)

    # ══ The tick ══════════════════════════════════════════════════════════════
    def step(self) -> None:
        self.tick += 1
        clock = self.clock
        hour_changed = clock.minute == 0

        for result in self.gatekeeper.drain():
            self._apply_cognition(result)

        self._refresh_shocks()

        for agent in self.agents.values():
            self._update_needs(agent)
            self._think(agent, clock.hour, hour_changed)
            self._move(agent)
            self._act(agent)
            agent.mood = self._mood(agent)

        merchants = [a for a in self.agents.values()
                     if a.role is AgentRole.MERCHANT and a.activity is Activity.WORKING]
        pool = self.economy.take_merchant_commission()
        for m in merchants:
            m.wallet += pool / len(merchants)
            self.rt[m.id].earned += pool / len(merchants)

        self.economy.tick_decay()
        self.economy.set_money_factor(sum(a.wallet for a in self.agents.values()), self._reference_wallets)
        self.economy.update_prices()

        self._detect_encounters()

        if self.tick % TICKS_PER_HOUR == 0:
            self.economy.close_hour()
            point = self._market_point()
            self.history.append(point)
            self._new_points.append(point)
            for a in self.agents.values():
                rt = self.rt[a.id]
                if rt.earned >= 0.5:
                    self._effect("coins", a.id, f"+{rt.earned:.1f}c")
                rt.earned = 0.0

        self.bubbles = {k: b for k, b in self.bubbles.items() if b.expires_tick > self.tick}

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

    def _think(self, a: AgentState, hour: int, hour_changed: bool) -> None:
        rt = self.rt[a.id]
        if self.tick < rt.talk_until or self.tick < rt.busy_until:
            return
        sch = rt.schedule
        mind = a.bdi
        here = (round(a.x), round(a.y))

        # 1. Perceive
        bdi.perceive(mind.beliefs, actual_bread_price=self.economy.prices[BREAD],
                     at_market=self.grid.zone_at(here) is ZoneName.MARKET)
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

        if bdi.should_reconsider(mind.intention, mind.desires,
                                 hour_changed=hour_changed, override_changed=override_changed):
            price = self.economy.prices[BREAD]
            ctx = bdi.Context(
                tick=self.tick,
                sleep_window=in_window(hour, sch.sleep, sch.wake),
                on_shift=in_window(hour, sch.work_start, sch.work_end),
                leisure=in_window(hour, sch.work_end, sch.sleep),
                has_bread=a.inventory[BREAD] > 0,
                can_shop=a.wallet >= price and self.tick >= rt.trade_retry_at,
                bread_price=price,
                bread_base_price=self.economy.base_prices[BREAD],
                override=rt.override,
            )
            fresh = bdi.deliberate(a, mind.desires, ctx)
            cur = mind.intention
            if cur is None or cur.status != "active" or fresh.goal is not cur.goal:
                mind.intention = fresh
                rt.goal, rt.path = None, []

        # Steer toward the current plan step.
        step = bdi.current_step(mind.intention)
        target = self._step_target(a, step) if step else None
        if target is not None and target != rt.goal:
            rt.goal = target
            path = self.grid.astar(here, target)
            rt.path = path[1:] if path else []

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

        if int(e.supply[BREAD]) < 1 or buyer.wallet < price:
            e.note_unfilled(BREAD, BUY_QTY)
            e.unmet[BREAD] += BUY_QTY
            rt.trade_retry_at = self.tick + TRADE_RETRY_TICKS
            self._remember(buyer, f"Market had no bread I could afford ({price:.2f}c).")
            return

        hoarders = set(buyer.bdi.beliefs.known_hoarders)
        sellers = [m for m in self.agents.values()
                   if m.role is AgentRole.MERCHANT and m.id != buyer.id
                   and m.activity is not Activity.SLEEPING
                   and self.grid.zone_at((round(m.x), round(m.y))) is ZoneName.MARKET]
        if not sellers:
            p = e.buy(BREAD, BUY_QTY, buyer.wallet)
            buyer.wallet -= p.cost
            buyer.inventory[BREAD] += p.bought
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
        # Dramatic moment → the only market event allowed to reach cognition.
        if not self._warming and self.gatekeeper.try_betrayal(victim.id, defector.id):
            self.gatekeeper.submit(self._situation(victim, defector, kind="betrayal", grievance=grievance))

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
    def _detect_encounters(self) -> None:
        if self._warming:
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
        self.gatekeeper.submit(self._situation(speaker, listener, kind="encounter"))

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

        listener = self.agents.get(s.partner_id) if s.partner_id else None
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
            self._remember(speaker, f'{stamp} · Reacted to {s.shock.value if s.shock else "news"}: "{d.dialogue}"',
                           stamp=False)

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

        if d.social_post:
            kind = ("complaint" if d.action is DecisionAction.COMPLAIN
                    else "rumor" if d.action is DecisionAction.SPREAD_RUMOR
                    else "news" if speaker.role is AgentRole.JOURNALIST or s.kind == "shock"
                    else "chatter")
            self._post(speaker.id, speaker.name, speaker.role, d.social_post, kind, res.source)

    def _propagate_rumor(self, speaker: AgentState, listener: AgentState) -> None:
        known = listener.bdi.beliefs.active_rumors
        unknown = [r for r in speaker.bdi.beliefs.active_rumors if r not in known]
        if not unknown or self._trust(listener, speaker.id) < -0.3:
            return
        rid = unknown[-1]
        known.append(rid)
        self.rumors[rid].reach += 1
        self._effect("rumor", listener.id, "💬 rumor")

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
            self.rumors[rid] = Rumor(id=rid, text=ev.message or "", origin_id=origin.id, created_tick=self.tick)
            origin.bdi.beliefs.active_rumors.append(rid)
            self._remember(origin, f'A voice whispered: "{ev.message}"')
            self._effect("rumor", origin.id, "🤫 whisper")

        self._post("god", "The Heavens", None, shock.label, "system", "engine")
        self._refresh_shocks()
        for a in reactors:
            self.gatekeeper.submit(
                self._situation(a, None, kind="shock", shock=ev.type, shock_message=ev.message), smart=True
            )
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
            e.tax_rate, self._tax_override = 0.05, None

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
        return WorldSnapshot(
            clock=self.clock,
            paused=self.paused,
            speed=self.speed,
            agents=[a.model_copy(deep=True) for a in self.agents.values()],
            market=self.economy.to_schema(),
            history=list(self.history),
            posts=list(self.posts)[-60:],
            conversations=list(self.conversations)[-60:],
            trades=list(self.trades)[-60:],
            bubbles=list(self.bubbles.values()),
            rumors=list(self.rumors.values()),
            active_shocks=list(self.shocks),
            cognition=self.gatekeeper.meter(),
        )

    def _drain_pending(self) -> None:
        self._new_points, self._new_posts, self._new_convos, self._new_trades, self._effects = [], [], [], [], []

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
            effects=self._effects[-MAX_EFFECTS_PER_FRAME:],
            bubbles=list(self.bubbles.values()),
            rumors=list(self.rumors.values()),
            active_shocks=list(self.shocks),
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

    def broadcast_snapshot(self) -> None:
        self._drain_pending()
        self._broadcast("snapshot", self.snapshot().model_dump_json())

    def broadcast_delta(self) -> None:
        self._broadcast("delta", self.delta().model_dump_json())


def _clamp(v: float) -> float:
    return round(max(-1.0, min(1.0, v)), 3)
