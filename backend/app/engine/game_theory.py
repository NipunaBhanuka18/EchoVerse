"""Repeated Prisoner's Dilemma bargaining at the Market — pure Python.

Every market purchase with a merchant on duty is one round of a repeated game
between buyer and seller:

                      seller COOPERATE            seller DEFECT
    buyer COOPERATE   fair trade, +0.08 trust     seller gouges +35%; buyer −0.25 trust
    buyer DEFECT      buyer stiffs seller 35%;    deadlock: no trade, −0.15 trust both
                      seller −0.25 trust

Strategy: Tit-for-Tat with forgiveness, tilted by personality greed, need
urgency and pairwise trust. All randomness comes from the engine's seeded RNG.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from app.schemas.world import Move, TradeOutcome

C, D = Move.COOPERATE, Move.DEFECT

SURPLUS = 0.35
FAIR_TRUST = 0.08
BETRAYAL_TRUST = -0.25
DEADLOCK_TRUST = -0.15
BASE_FORGIVENESS = 0.15
COOPERATIVE_BIAS = 0.25


@dataclass(frozen=True, slots=True)
class PlayerView:
    greed: float  # [0, 1] personality
    urgency: float  # [0, 1] how badly this trade matters right now
    trust: float  # [-1, 1] trust in the opponent
    opponent_last: Move | None  # opponent's move in our last round, if any


@dataclass(frozen=True, slots=True)
class Settlement:
    outcome: TradeOutcome
    price_multiplier: float | None  # buyer pays multiplier × market cost; None = no trade
    buyer_trust_delta: float  # buyer's trust in seller
    seller_trust_delta: float  # seller's trust in buyer


PAYOFFS: dict[tuple[Move, Move], Settlement] = {
    (C, C): Settlement(TradeOutcome.FAIR, 1.0, FAIR_TRUST, FAIR_TRUST),
    (C, D): Settlement(TradeOutcome.SELLER_DEFECTED, 1.0 + SURPLUS, BETRAYAL_TRUST, 0.0),
    (D, C): Settlement(TradeOutcome.BUYER_DEFECTED, 1.0 - SURPLUS, 0.0, BETRAYAL_TRUST),
    (D, D): Settlement(TradeOutcome.DEADLOCK, None, DEADLOCK_TRUST, DEADLOCK_TRUST),
}


def defect_probability(p: PlayerView) -> float:
    """Temptation to defect in a fresh (or post-cooperation) round."""
    t = 0.45 * p.greed + 0.35 * p.urgency - 0.5 * p.trust - COOPERATIVE_BIAS
    return max(0.0, min(0.9, t))


def forgiveness(p: PlayerView) -> float:
    """Chance to cooperate anyway after the opponent defected last time."""
    return max(0.0, min(0.8, BASE_FORGIVENESS + 0.25 * max(0.0, p.trust) + 0.2 * (1 - p.greed)))


def choose_move(p: PlayerView, rng: random.Random) -> Move:
    """Tit-for-Tat with forgiveness. Always draws exactly two numbers so the RNG
    stream stays aligned regardless of branch (determinism across refactors)."""
    r_forgive, r_tempt = rng.random(), rng.random()
    if p.opponent_last is D and r_forgive >= forgiveness(p):
        return D  # retaliate
    return D if r_tempt < defect_probability(p) else C


def settle(buyer: Move, seller: Move) -> Settlement:
    return PAYOFFS[(buyer, seller)]
