"""WorldEngine — the deterministic heart of EchoVerse.

One tick = one game minute (150 ms wall-clock at 1x). Movement, needs, work,
wages, shopping and prices are pure Python driven by a seeded RNG: given the
same seed and the same cognition outputs, two runs are identical.

The loop never awaits cognition. Encounters and God Mode shocks are handed to
the `CognitiveGatekeeper`; decisions come back as *intents* which the engine
translates into goals it computes itself.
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
from app.engine.economy import BREAD, TICKS_PER_HOUR, Economy
from app.engine.map_grid import HOMES, MapGrid, Tile
from app.engine.residents import RESIDENTS, ResidentSeed, Schedule
from app.schemas.world import (
    Activity,
    ActiveShock,
    AgentFrame,
    AgentRole,
    AgentState,
    Clock,
    DecisionAction,
    GodModeEvent,
    MarketPoint,
    Personality,
    ResourceType,
    Rumor,
    ShockType,
    SocialPost,
    SpeechBubble,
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
MAX_MEMORIES = 12
MAX_POSTS = 200
MAX_HISTORY = 24 * 14

HUNGER_AWAKE, HUNGER_ASLEEP = 0.07, 0.035
ENERGY_AWAKE, ENERGY_WORK, ENERGY_SLEEP = 0.05, 0.08, 0.2
BREAD_SATIETY = 35.0
HUNGRY_AT = 60.0

WORK_ZONE: dict[AgentRole, ZoneName] = {
    AgentRole.FARMER: ZoneName.FARM,
    AgentRole.MINER: ZoneName.MINE,
    AgentRole.MERCHANT: ZoneName.MARKET,
    AgentRole.GUARD: ZoneName.TOWN_SQUARE,
    AgentRole.JOURNALIST: ZoneName.TOWN_SQUARE,
}

LEISURE_INTENTS = frozenset({
    DecisionAction.SOCIALIZE, DecisionAction.SPREAD_RUMOR, DecisionAction.COMPLAIN, DecisionAction.IDLE,
})

LISTENER_REACTIONS = {
    "warm": ("Ha, true!", "Agreed!", "Good to hear.", "You're right."),
    "cold": ("Hmph.", "If you say so...", "Whatever.", "Not convinced."),
    "rumor": ("No way!", "Really?!", "I must tell someone...", "Is that true?"),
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
    goal_kind: str = "idle"
    override: DecisionAction | None = None
    override_until: int = 0
    talk_until: int = 0
    busy_until: int = 0
    leisure_spot: Tile | None = None


class WorldEngine:
    def __init__(self, gatekeeper: CognitiveGatekeeper, seed: int = 42, tick_interval_ms: int = 150) -> None:
        self.gatekeeper = gatekeeper
        self.seed = seed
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
        self.tick = 0
        self.economy = Economy()
        self.agents: dict[str, AgentState] = {}
        self.rt: dict[str, Runtime] = {}
        self.posts: deque[SocialPost] = deque(maxlen=MAX_POSTS)
        self.history: deque[MarketPoint] = deque(maxlen=MAX_HISTORY)
        self.bubbles: dict[str, SpeechBubble] = {}
        self.rumors: dict[str, Rumor] = {}
        self.shocks: list[ActiveShock] = []
        self._post_seq = 0
        self._tax_override: float | None = None
        self._adjacent: set[tuple[str, str]] = set()
        self._new_posts: list[SocialPost] = []
        self._new_points: list[MarketPoint] = []
        self.gatekeeper.reset_cooldowns()

        work_slots = self._allocate_work_tiles()
        for seed, home in zip(RESIDENTS, HOMES, strict=True):
            self._spawn(seed, home, work_slots[seed.id])
        self._reference_wallets = sum(a.wallet for a in self.agents.values())
        self.economy.set_money_factor(self._reference_wallets, self._reference_wallets)
        self.history.append(self._market_point())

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
        self.agents[s.id] = AgentState(
            id=s.id,
            name=s.name,
            role=s.role,
            personality=Personality(temperament=s.temperament, traits=list(s.traits), bio=s.bio),
            x=float(home[0]),
            y=float(home[1]),
            home=home,
            work=work,
            hunger=round(self.rng.uniform(15, 45), 2),
            energy=round(self.rng.uniform(70, 95), 2),
            wallet=float(s.wallet),
            inventory={ResourceType.BREAD: s.bread, ResourceType.ORE: 0},
        )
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

        for result in self.gatekeeper.drain():
            self._apply_cognition(result)

        self._refresh_shocks()

        for agent in self.agents.values():
            self._update_needs(agent)
            self._plan(agent, clock.hour)
            self._move(agent)
            self._act(agent)
            agent.mood = self._mood(agent)

        merchants = [a for a in self.agents.values()
                     if a.role is AgentRole.MERCHANT and a.activity is Activity.WORKING]
        pool = self.economy.take_merchant_commission()
        for m in merchants:
            m.wallet += pool / len(merchants)

        self.economy.tick_decay()
        self.economy.set_money_factor(sum(a.wallet for a in self.agents.values()), self._reference_wallets)
        self.economy.update_prices()

        self._detect_encounters()

        if self.tick % TICKS_PER_HOUR == 0:
            self.economy.close_hour()
            point = self._market_point()
            self.history.append(point)
            self._new_points.append(point)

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
        # Eat from pocket whenever hungry and holding bread (not while asleep).
        if not asleep and a.hunger >= HUNGRY_AT and a.inventory[BREAD] > 0:
            a.inventory[BREAD] -= 1
            a.hunger = max(0.0, a.hunger - BREAD_SATIETY)
            self.rt[a.id].busy_until = self.tick + 5
            a.activity = Activity.EATING

    @staticmethod
    def _mood(a: AgentState) -> str:
        if a.hunger >= 90:
            return "starving"
        if a.energy < 15:
            return "exhausted"
        if a.wallet < 5:
            return "broke"
        if a.hunger >= 65:
            return "hungry"
        if a.wallet > 200:
            return "thriving"
        return "content"

    # ── Planning (pure, deterministic) ───────────────────────────────────────
    def _market_spot(self, a: AgentState) -> Tile:
        tiles = self.grid.zone_tiles(ZoneName.MARKET)
        return tiles[int(a.id[1:]) % len(tiles)]

    def _square_spot(self, a: AgentState) -> Tile:
        rt = self.rt[a.id]
        if rt.leisure_spot is None:
            rt.leisure_spot = self.rng.choice(self.grid.zone_tiles(ZoneName.TOWN_SQUARE))
        return rt.leisure_spot

    def _plan(self, a: AgentState, hour: int) -> None:
        rt = self.rt[a.id]
        if self.tick < rt.talk_until or self.tick < rt.busy_until:
            return
        sch = rt.schedule
        price = self.economy.prices[BREAD]

        if rt.override and self.tick >= rt.override_until:
            rt.override = None
        if hour == sch.sleep % 24:
            rt.leisure_spot = None  # pick a fresh hangout spot tomorrow

        on_shift = in_window(hour, sch.work_start, sch.work_end)
        if on_shift and rt.override in LEISURE_INTENTS:
            rt.override = None  # gossip waits until the shift ends

        kind: str
        goal: Tile
        if in_window(hour, sch.sleep, sch.wake):
            kind, goal = "sleep", a.home
        elif a.hunger >= HUNGRY_AT and a.inventory[BREAD] == 0 and a.wallet >= price:
            kind, goal = "shop", self._market_spot(a)
        elif a.energy < 15:
            kind, goal = "rest", a.home
        elif rt.override is not None:
            kind, goal = self._override_goal(a, rt.override)
        elif on_shift:
            kind, goal = "work", a.work
        elif in_window(hour, sch.work_end, sch.sleep):
            kind, goal = "leisure", self._square_spot(a)
        else:
            kind, goal = "home", a.home

        if goal != rt.goal or kind != rt.goal_kind:
            rt.goal, rt.goal_kind = goal, kind
            here = (round(a.x), round(a.y))
            path = self.grid.astar(here, goal)
            rt.path = path[1:] if path else []

    def _override_goal(self, a: AgentState, action: DecisionAction) -> tuple[str, Tile]:
        match action:
            case DecisionAction.WORK:
                return "work", a.work
            case DecisionAction.BUY_FOOD:
                return "shop", self._market_spot(a)
            case DecisionAction.REST:
                return "rest", a.home
            case DecisionAction.SOCIALIZE | DecisionAction.SPREAD_RUMOR | DecisionAction.COMPLAIN:
                return "leisure", self._square_spot(a)
            case _:
                return "idle", (round(a.x), round(a.y))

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

    # ── Actions at destination ───────────────────────────────────────────────
    def _act(self, a: AgentState) -> None:
        rt = self.rt[a.id]
        if self.tick < rt.talk_until:
            a.activity = Activity.TALKING
            return
        if self.tick < rt.busy_until or rt.path:
            return
        match rt.goal_kind:
            case "sleep" | "rest":
                a.activity = Activity.SLEEPING
            case "work":
                a.activity = Activity.WORKING
                self.economy.produce(a.role)
                a.wallet += self.economy.pay_wage_tick(a.role)
            case "shop":
                p = self.economy.buy(BREAD, 2, a.wallet)
                a.wallet -= p.cost
                a.inventory[BREAD] += p.bought
                a.activity = Activity.SHOPPING
                rt.busy_until = self.tick + 8
                if p.bought == 0:
                    self._remember(a, f"Market had no bread I could afford ({p.unit_price:.2f}c).")
                rt.goal_kind = "idle"  # replan next tick
            case _:
                a.activity = Activity.IDLE

    # ══ Cognition triggers ════════════════════════════════════════════════════
    def _detect_encounters(self) -> None:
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
            rt = self.rt[ag.id]
            rt.talk_until = self.tick + TALK_TICKS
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
    ) -> Situation:
        c = self.clock
        rumor = None
        if partner is not None:
            unknown = [r for r in a.known_rumors if r not in partner.known_rumors]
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
            trust_in_partner=a.trust.get(partner.id, 0.0) if partner else 0.0,
            bread_price=round(self.economy.prices[BREAD], 3),
            bread_base_price=self.economy.base_prices[BREAD],
            ore_price=round(self.economy.prices[ResourceType.ORE], 3),
            ore_base_price=self.economy.base_prices[ResourceType.ORE],
            tax_rate=self.economy.tax_rate,
            shock=shock,
            shock_message=shock_message,
            rumor_to_share=rumor,
        )

    def _apply_cognition(self, res: CognitionResult) -> None:
        s, d = res.situation, res.decision
        speaker = self.agents.get(s.speaker_id)
        if speaker is None:  # stale result from before a reset
            return
        rt = self.rt[speaker.id]
        stamp = f"D{self.clock.day} {self.clock.hour:02d}:{self.clock.minute:02d}"

        self.bubbles[speaker.id] = SpeechBubble(agent_id=speaker.id, text=d.dialogue,
                                                expires_tick=self.tick + BUBBLE_TICKS)
        if d.action is not DecisionAction.IDLE:
            rt.override, rt.override_until = d.action, self.tick + OVERRIDE_TICKS

        listener = self.agents.get(s.partner_id) if s.partner_id else None
        if listener is not None:
            speaker.trust[listener.id] = _clamp(speaker.trust.get(listener.id, 0.0) + d.trust_delta)
            listener.trust[speaker.id] = _clamp(listener.trust.get(speaker.id, 0.0) + d.trust_delta * 0.5)
            self._remember(speaker, f'{stamp} · Told {listener.name.split()[0]}: "{d.dialogue}"', stamp=False)
            self._remember(listener, f'{stamp} · {speaker.name.split()[0]} said: "{d.dialogue}"', stamp=False)

            reaction = "warm" if d.trust_delta >= 0 else "cold"
            if d.action is DecisionAction.SPREAD_RUMOR and s.rumor_to_share:
                reaction = "rumor"
                self._propagate_rumor(speaker, listener)
            opts = LISTENER_REACTIONS[reaction]
            self.bubbles[listener.id] = SpeechBubble(
                agent_id=listener.id,
                text=opts[(self.tick + int(listener.id[1:])) % len(opts)],
                expires_tick=self.tick + BUBBLE_TICKS - 10,
            )
        else:
            self._remember(speaker, f'{stamp} · Reacted to {s.shock.value if s.shock else "news"}: "{d.dialogue}"',
                           stamp=False)

        if d.social_post:
            kind = ("complaint" if d.action is DecisionAction.COMPLAIN
                    else "rumor" if d.action is DecisionAction.SPREAD_RUMOR
                    else "news" if speaker.role is AgentRole.JOURNALIST or s.kind == "shock"
                    else "chatter")
            self._post(speaker.id, speaker.name, speaker.role, d.social_post, kind, res.source)

    def _propagate_rumor(self, speaker: AgentState, listener: AgentState) -> None:
        unknown = [r for r in speaker.known_rumors if r not in listener.known_rumors]
        if not unknown or listener.trust.get(speaker.id, 0.0) < -0.3:
            return
        rid = unknown[-1]
        listener.known_rumors.append(rid)
        self.rumors[rid].reach += 1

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
            self.economy.treasury -= amount * len(self.agents)

        reactors = self._shock_reactors(ev)
        if ev.type is ShockType.CUSTOM_RUMOR:
            rid = f"r{len(self.rumors) + 1}"
            origin = reactors[0]
            self.rumors[rid] = Rumor(id=rid, text=ev.message or "", origin_id=origin.id, created_tick=self.tick)
            origin.known_rumors.append(rid)
            self._remember(origin, f'A voice whispered: "{ev.message}"')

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

    def _post(self, author_id: str, name: str, role: AgentRole | None, content: str,
              kind: str, source: str) -> None:
        recent = list(self.posts)[-40:]
        if any(p.author_id == author_id and p.content == content for p in recent):
            return  # no copy-paste spam in the feed
        self._post_seq += 1
        c = self.clock
        post = SocialPost(id=self._post_seq, tick=self.tick, day=c.day, hour=c.hour, minute=c.minute,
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
            bubbles=list(self.bubbles.values()),
            rumors=list(self.rumors.values()),
            active_shocks=list(self.shocks),
            cognition=self.gatekeeper.meter(),
        )

    def delta(self) -> WorldDelta:
        d = WorldDelta(
            clock=self.clock,
            paused=self.paused,
            speed=self.speed,
            agents=[
                AgentFrame(id=a.id, x=round(a.x, 3), y=round(a.y, 3), activity=a.activity,
                           hunger=round(a.hunger, 1), energy=round(a.energy, 1),
                           wallet=round(a.wallet, 2), mood=a.mood)
                for a in self.agents.values()
            ],
            market=self.economy.to_schema(),
            new_points=self._new_points,
            new_posts=self._new_posts,
            bubbles=list(self.bubbles.values()),
            active_shocks=list(self.shocks),
            cognition=self.gatekeeper.meter(),
        )
        self._new_points, self._new_posts = [], []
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
        self._new_points, self._new_posts = [], []
        self._broadcast("snapshot", self.snapshot().model_dump_json())

    def broadcast_delta(self) -> None:
        self._broadcast("delta", self.delta().model_dump_json())


def _clamp(v: float) -> float:
    return round(max(-1.0, min(1.0, v)), 3)
