"""Offline, zero-cost, zero-latency cognition.

Deterministic personality-driven templates: the same `Situation` always yields
the same `AgentDecision` (selection uses a stable CRC32, never Python's salted
`hash()`), so mock runs are reproducible and testable.
"""

from __future__ import annotations

import zlib

from app.brain.situation import Situation
from app.schemas.world import AgentDecision, AgentRole, DecisionAction, ShockType, Temperament

A, T = DecisionAction, Temperament

BASE_TRUST: dict[Temperament, float] = {
    T.CHEERFUL: 0.08,
    T.GRUMPY: -0.04,
    T.ANXIOUS: 0.02,
    T.AMBITIOUS: 0.03,
    T.GOSSIPY: 0.06,
    T.STOIC: 0.02,
}

CHATTER: dict[Temperament, tuple[str, ...]] = {
    T.CHEERFUL: (
        "Lovely day, {partner}! The town feels alive.",
        "{partner}! Good to see you — how's work treating you?",
        "Bread smells great at the market today, {partner}.",
    ),
    T.GRUMPY: (
        "Hmph. Another day, another coin taxed, {partner}.",
        "Don't block the road, {partner}. Some of us work.",
        "Prices this, prices that. Nobody listens to us, {partner}.",
    ),
    T.ANXIOUS: (
        "{partner}, do you think the harvest will hold up?",
        "I keep checking my wallet, {partner}. Is that normal?",
        "Something feels off in town lately, {partner}...",
    ),
    T.AMBITIOUS: (
        "{partner}, I've got a plan to double my earnings.",
        "The market rewards the bold, {partner}.",
        "Work smarter, {partner}. I'm aiming for the top.",
    ),
    T.GOSSIPY: (
        "{partner}! You'll never guess what I heard by the well.",
        "Between us, {partner}, the merchants are up to something.",
        "Have you noticed who's been spending big lately, {partner}?",
    ),
    T.STOIC: (
        "{partner}.",
        "Steady work, steady bread, {partner}.",
        "We endure, {partner}. As always.",
    ),
}

PRICE_RANTS: tuple[str, ...] = (
    "Bread up {infl:.0%}. Who's profiting? #EchoVerse",
    "Paid {bread}c for one loaf today. One. Loaf.",
    "At this rate we'll be trading ore for crumbs.",
    "Someone explain why bread costs {bread}c now?",
)
BROKE_RANTS: tuple[str, ...] = (
    "Hungry and broke. Bread at {bread}c is robbery.",
    "Skipped dinner again. {bread}c a loaf is a joke.",
    "Wages don't cover bread anymore. Something has to give.",
)

ROLE_POSTS: dict[AgentRole, tuple[str, ...]] = {
    AgentRole.FARMER: ("Fields look {mood} today. Bread at {bread}c.",),
    AgentRole.MINER: ("Ore's fetching {ore}c a load. Back to the seam.",),
    AgentRole.MERCHANT: ("Stall open! Bread {bread}c, ore {ore}c. Come early.",),
    AgentRole.GUARD: ("All quiet in the square. Mind your purses.",),
    AgentRole.JOURNALIST: ("HERALD: bread trades at {bread}c ({infl:+.0%} vs base). Town mood: {mood}.",),
}

SHOCK_LINES: dict[ShockType, dict[str, str]] = {
    ShockType.DROUGHT: {
        "say": "The fields are cracking. Stock up on bread while you can!",
        "post": "DROUGHT hits EchoVerse. Bread at {bread}c and rising — farmers fear the worst.",
    },
    ShockType.GOLD_RUSH: {
        "say": "Gold in the mine! Every pick in town is heading north!",
        "post": "GOLD RUSH! Ore jumps to {ore}c. Miners' wages soar.",
    },
    ShockType.TAX_HIKE: {
        "say": "They raised the tax to {tax:.0%}? Outrageous.",
        "post": "Council hikes tax to {tax:.0%}. Wallets feel lighter tonight.",
    },
    ShockType.STIMULUS: {
        "say": "Free coins from the treasury! Let's go shopping!",
        "post": "STIMULUS lands in every wallet. Watch bread prices ({bread}c) closely...",
    },
    ShockType.CUSTOM_RUMOR: {
        "say": "Psst — I heard: {rumor}",
        "post": "Rumor mill: \"{rumor}\" — can anyone confirm?",
    },
}


BETRAYAL_LINES: tuple[str, ...] = (
    "{partner}, you cheated me! {grievance}",
    "Shame on you, {partner}. I won't forget this.",
    "Everyone will hear what you did at the market, {partner}!",
)
BOYCOTT_LINES: tuple[str, ...] = (
    "Breaking: the town has turned its back on {partner_full}.",
    "No one is trading with {partner}'s stall today. Remarkable scenes.",
    "The market has spoken, and it isn't buying from {partner}.",
)
BOYCOTT_BULLETINS: tuple[str, ...] = (
    "HERALD: TRADE BOYCOTT declared against {partner_full}. {grievance}",
    "HERALD: Villagers shun {partner_full}'s stall for a day. {grievance}",
    "HERALD: {partner_full} faces a town-wide boycott. {grievance}",
)
CALL_OUTS: tuple[str, ...] = (
    "PSA: {partner_full} ripped me off at the market. {grievance} #hoarder",
    "Don't trade with {partner_full}. {grievance}",
    "Fair warning, neighbours: {partner_full} plays dirty. {grievance}",
)


def _pick(options: tuple[str, ...], key: str) -> str:
    return options[zlib.crc32(key.encode()) % len(options)]


def _jitter(key: str, spread: float = 0.04) -> float:
    return ((zlib.crc32(key.encode()) % 1000) / 1000.0 - 0.5) * 2 * spread


def _clip(v: float) -> float:
    return round(max(-1.0, min(1.0, v)), 3)


def _fmt(template: str, s: Situation) -> str:
    return template.format(
        partner=(s.partner_name or "friend").split()[0],
        partner_full=s.partner_name or "someone",
        grievance=s.grievance or "",
        bread=f"{s.bread_price:.2f}",
        ore=f"{s.ore_price:.2f}",
        infl=s.bread_inflation - 1.0,
        tax=s.tax_rate,
        mood=s.mood,
        rumor=s.shock_message or s.rumor_to_share or "",
    )


def decide(s: Situation) -> AgentDecision:
    key = f"{s.speaker_id}|{s.partner_id}|{s.tick}"
    trust = BASE_TRUST[s.temperament] + _jitter(key)

    # 1. God Mode shock reaction.
    if s.kind == "shock" and s.shock is not None:
        lines = SHOCK_LINES[s.shock]
        posts = s.role is AgentRole.JOURNALIST or s.temperament in (T.GOSSIPY, T.GRUMPY, T.ANXIOUS)
        action = {
            ShockType.DROUGHT: A.BUY_FOOD,
            ShockType.GOLD_RUSH: A.WORK,
            ShockType.TAX_HIKE: A.COMPLAIN,
            ShockType.STIMULUS: A.BUY_FOOD,
            ShockType.CUSTOM_RUMOR: A.SPREAD_RUMOR,
        }[s.shock]
        return AgentDecision(
            action=action,
            dialogue=_fmt(lines["say"], s)[:160],
            social_post=_fmt(lines["post"], s)[:240] if posts else None,
            trust_delta=0.0,
        )

    # 2. Betrayal in a market trade: accuse, and usually call them out publicly.
    if s.kind == "betrayal":
        quiet = s.temperament is T.STOIC and zlib.crc32(key.encode()) % 2 == 0
        return AgentDecision(
            action=A.COMPLAIN,
            dialogue=_fmt(_pick(BETRAYAL_LINES, key), s)[:160],
            social_post=None if quiet else _fmt(_pick(CALL_OUTS, key), s)[:240],
            trust_delta=-0.1 - (0.1 if s.temperament is T.GRUMPY else 0.0),
        )

    # 2b. Town-news bulletin announcing an emergent trade boycott.
    if s.kind == "boycott":
        return AgentDecision(
            action=A.SOCIALIZE,
            dialogue=_fmt(_pick(BOYCOTT_LINES, key), s)[:160],
            social_post=_fmt(_pick(BOYCOTT_BULLETINS, key), s)[:240],
            trust_delta=0.0,
        )

    # 3. Gossip propagation.
    if s.rumor_to_share and (s.temperament in (T.GOSSIPY, T.ANXIOUS) or zlib.crc32(key.encode()) % 2 == 0):
        return AgentDecision(
            action=A.SPREAD_RUMOR,
            dialogue=f"Did you hear? {s.rumor_to_share}"[:160],
            social_post=(f"Heard from a friend: {s.rumor_to_share}"[:240]
                         if s.temperament is T.GOSSIPY else None),
            trust_delta=_clip(trust + 0.05),
        )

    # 4. Survival pressure.
    if s.hunger >= 70:
        can_afford = s.wallet >= s.bread_price
        return AgentDecision(
            action=A.BUY_FOOD if can_afford else A.COMPLAIN,
            dialogue=(f"I'm starving, {_fmt('{partner}', s)}. Off to the market."
                      if can_afford else f"I can't even afford bread at {s.bread_price:.2f}c..."),
            social_post=None if can_afford else _fmt(_pick(BROKE_RANTS, key), s),
            trust_delta=_clip(trust - (0.05 if s.temperament is T.GRUMPY else 0.0)),
        )

    if s.bread_inflation >= 1.6:
        loud = s.temperament in (T.GRUMPY, T.ANXIOUS) or s.role is AgentRole.JOURNALIST
        return AgentDecision(
            action=A.COMPLAIN,
            dialogue=f"Bread at {s.bread_price:.2f}c? It was {s.bread_base_price:.0f}c not long ago!",
            social_post=_fmt(_pick(PRICE_RANTS, key), s) if loud else None,
            trust_delta=_clip(trust - 0.02),
        )

    if s.energy < 20:
        return AgentDecision(action=A.REST, dialogue="I'm dead on my feet. Heading home.",
                             social_post=None, trust_delta=_clip(trust))

    if s.wallet < 8:
        return AgentDecision(action=A.WORK, dialogue="Nearly out of coin. Need an extra shift.",
                             social_post=None, trust_delta=_clip(trust))

    # 5. Everyday chatter, occasionally posted.
    line = _fmt(_pick(CHATTER[s.temperament], key), s)
    post = None
    if zlib.crc32(f"post|{key}".encode()) % 5 == 0:
        post = _fmt(ROLE_POSTS[s.role][0], s)
    action = A.SOCIALIZE if s.temperament in (T.CHEERFUL, T.GOSSIPY) else A.WORK
    return AgentDecision(action=action, dialogue=line[:160], social_post=post, trust_delta=_clip(trust))
