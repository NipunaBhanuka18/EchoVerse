"""Belief–Desire–Intention (BDI) reasoning — pure, deterministic, $0.

The cycle each tick (for an agent that isn't busy):

1. **perceive** — update `Beliefs` from what the agent can observe. Prices are
   only seen accurately at the Market; elsewhere the belief drifts slowly.
2. **appraise** — recompute `Desires` (survival, wealth, reputation) from the
   body, the wallet, personality and beliefs.
3. **reconsider?** — a committed `Intention` is kept unless it finished, an
   urgent desire pre-empts it, the hour turned, or cognition injected a new intent.
4. **deliberate** — score every option with a utility built from desires and
   context; the winner becomes the new intention with a multi-step plan.

The LLM never runs here. Cognition can only *nudge* deliberation through a
bonus on one option (see `Context.override`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.schemas.world import (
    AgentState,
    Beliefs,
    DecisionAction,
    Desires,
    Intention,
    IntentionGoal,
    Temperament,
)

G = IntentionGoal

TEMPERAMENT_GREED: dict[Temperament, float] = {
    Temperament.AMBITIOUS: 0.75,
    Temperament.GRUMPY: 0.55,
    Temperament.GOSSIPY: 0.4,
    Temperament.ANXIOUS: 0.35,
    Temperament.STOIC: 0.3,
    Temperament.CHEERFUL: 0.2,
}

BASE_REPUTATION: dict[Temperament, float] = {
    Temperament.GOSSIPY: 0.7,
    Temperament.CHEERFUL: 0.6,
    Temperament.ANXIOUS: 0.45,
    Temperament.STOIC: 0.4,
    Temperament.AMBITIOUS: 0.35,
    Temperament.GRUMPY: 0.3,
}

PLANS: dict[IntentionGoal, tuple[str, ...]] = {
    G.EAT: ("walk_market", "trade", "eat"),
    G.WORK: ("walk_work", "work"),
    G.REST: ("walk_home", "rest"),
    G.SLEEP: ("walk_home", "sleep"),
    G.SOCIALIZE: ("walk_square", "mingle"),
    G.GO_HOME: ("walk_home", "idle"),
}
DURATIVE_STEPS = frozenset({"work", "rest", "sleep", "mingle", "idle"})

OVERRIDE_GOAL: dict[DecisionAction, IntentionGoal] = {
    DecisionAction.WORK: G.WORK,
    DecisionAction.BUY_FOOD: G.EAT,
    DecisionAction.REST: G.REST,
    DecisionAction.SOCIALIZE: G.SOCIALIZE,
    DecisionAction.SPREAD_RUMOR: G.SOCIALIZE,
    DecisionAction.COMPLAIN: G.SOCIALIZE,
}
OVERRIDE_BONUS = 0.4
NUDGE_BONUS = 1.0  # lifts EAT above any waking option (work ≤ 0.9, rest ≤ 0.95)
URGENT_SURVIVAL = 0.75
PERCEPTION_AT_MARKET = 0.25
PERCEPTION_ELSEWHERE = 0.01


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _clip(v: float) -> float:
    return round(max(0.0, min(1.0, v)), 3)


def hunger_drive(hunger: float) -> float:
    return _sigmoid((hunger - 60.0) / 6.0)


def fatigue_drive(energy: float) -> float:
    return _sigmoid((15.0 - energy) / 4.0)


@dataclass(frozen=True, slots=True)
class Context:
    tick: int
    sleep_window: bool
    on_shift: bool
    leisure: bool
    has_bread: bool
    can_shop: bool
    bread_price: float
    bread_base_price: float
    override: DecisionAction | None = None
    # A visitor's "Go to Market" nudge (external input, like God Mode). Not cognition: it may
    # outrank a shift, but never sleep, and only when the agent can actually buy bread.
    nudge_market: bool = False


# ── 1. Perceive ───────────────────────────────────────────────────────────────
def perceive(b: Beliefs, *, actual_bread_price: float, at_market: bool) -> None:
    rate = PERCEPTION_AT_MARKET if at_market else PERCEPTION_ELSEWHERE
    b.perceived_bread_price = round(
        b.perceived_bread_price + rate * (actual_bread_price - b.perceived_bread_price), 4
    )


# ── 2. Appraise ───────────────────────────────────────────────────────────────
def appraise(a: AgentState, *, bread_base_price: float) -> Desires:
    beliefs = a.bdi.beliefs
    survival = max(hunger_drive(a.hunger), fatigue_drive(a.energy))
    # Perceived inflation makes everyone hungrier for coin.
    inflation = max(-0.5, min(1.5, beliefs.perceived_bread_price / bread_base_price - 1.0))
    poverty = 1.0 - min(a.wallet, 150.0) / 150.0
    wealth = (0.6 * a.personality.greed + 0.4 * poverty) * (1.0 + 0.3 * inflation)
    grievances = min(3, len(beliefs.known_hoarders))
    reputation = BASE_REPUTATION[a.personality.temperament] + 0.1 * grievances
    return Desires(survival=_clip(survival), wealth=_clip(wealth), reputation=_clip(reputation))


# ── 3. Reconsider ─────────────────────────────────────────────────────────────
def reconsider_reason(
    i: Intention | None, d: Desires, *, hour_changed: bool, override_changed: bool, nudged: bool = False
) -> str | None:
    """Why the agent should re-deliberate now, or None to stay committed."""
    if i is None:
        return "no_intention"
    if i.status == "done":
        return "intention_done"
    if i.status == "failed":
        return "intention_failed"
    if override_changed:
        return "cognition_nudge"
    if nudged:
        return "visitor_nudge"  # an external input, counted apart from cognition
    if hour_changed:
        return "hour_boundary"
    if d.survival >= URGENT_SURVIVAL and i.goal not in (G.EAT, G.REST, G.SLEEP):
        return "urgent_survival"
    return None


def should_reconsider(
    i: Intention | None, d: Desires, *, hour_changed: bool, override_changed: bool
) -> bool:
    return reconsider_reason(i, d, hour_changed=hour_changed, override_changed=override_changed) is not None


# ── 4. Deliberate ─────────────────────────────────────────────────────────────
def option_utilities(a: AgentState, d: Desires, ctx: Context) -> dict[IntentionGoal, float]:
    eat_feasible = ctx.has_bread or ctx.can_shop
    u: dict[IntentionGoal, float] = {
        G.SLEEP: 1.0 if ctx.sleep_window else 0.0,
        G.EAT: hunger_drive(a.hunger) * (1.0 if eat_feasible else 0.1),
        G.REST: fatigue_drive(a.energy) * 0.95,
        G.WORK: (0.55 + 0.35 * d.wealth) if ctx.on_shift else 0.0,
        G.SOCIALIZE: (0.35 + 0.4 * d.reputation) if ctx.leisure else 0.0,
        G.GO_HOME: 0.25,
    }
    if ctx.override is not None and ctx.override in OVERRIDE_GOAL:
        goal = OVERRIDE_GOAL[ctx.override]
        leisure_intent = goal is G.SOCIALIZE
        allowed = not ctx.sleep_window and not (leisure_intent and ctx.on_shift)
        if goal is G.EAT and not eat_feasible:
            allowed = False
        if allowed:
            u[goal] += OVERRIDE_BONUS
    if ctx.nudge_market and ctx.can_shop and not ctx.sleep_window:
        u[G.EAT] += NUDGE_BONUS
    return u


def _reason(goal: IntentionGoal, a: AgentState, d: Desires, ctx: Context) -> str:
    match goal:
        case G.EAT if ctx.nudge_market and ctx.can_shop:
            return f"Nudged by a visitor — off to the market to trade for bread (hunger {a.hunger:.0f}/100)"
        case G.EAT:
            return (f"Hunger {a.hunger:.0f}/100 — bread believed ~{a.bdi.beliefs.perceived_bread_price:.2f}c"
                    + (", one in pocket" if ctx.has_bread else ", heading to the stalls"))
        case G.WORK:
            return f"On shift; wealth desire {d.wealth:.2f} with {a.wallet:.0f}c in wallet"
        case G.REST:
            return f"Energy {a.energy:.0f}/100 — too tired to function"
        case G.SLEEP:
            return "Night-time; body needs sleep"
        case G.SOCIALIZE:
            return f"Free time; reputation desire {d.reputation:.2f}"
        case _:
            return "Nothing pressing; heading home"


def deliberate(a: AgentState, d: Desires, ctx: Context) -> Intention:
    utilities = option_utilities(a, d, ctx)
    # Deterministic tie-break: enum declaration order.
    goal = max(utilities, key=lambda g: (utilities[g], -list(G).index(g)))
    plan = list(PLANS[goal])
    if goal is G.EAT and ctx.has_bread and not (ctx.nudge_market and ctx.can_shop):
        plan = ["eat"]  # (a market nudge walks to the stalls even with bread in pocket)
    overridden = ctx.override is not None and OVERRIDE_GOAL.get(ctx.override) is goal
    return Intention(
        goal=goal,
        plan=plan,
        since_tick=ctx.tick,
        utility=round(utilities[goal], 3),
        reason=_reason(goal, a, d, ctx),
        source="cognition" if overridden else "deliberation",
    )


def current_step(i: Intention | None) -> str | None:
    if i is None or i.status != "active" or i.step >= len(i.plan):
        return None
    return i.plan[i.step]


def advance(i: Intention) -> None:
    i.step += 1
    if i.step >= len(i.plan):
        i.status = "done"
