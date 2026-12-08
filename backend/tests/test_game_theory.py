import random

import pytest

from app.engine import game_theory as gt
from app.schemas.world import Move, TradeOutcome

C, D = Move.COOPERATE, Move.DEFECT


def view(**kw) -> gt.PlayerView:
    base = dict(greed=0.3, urgency=0.3, trust=0.0, opponent_last=None)
    base.update(kw)
    return gt.PlayerView(**base)


def test_payoff_matrix_matches_spec():
    cc, cd, dc, dd = gt.settle(C, C), gt.settle(C, D), gt.settle(D, C), gt.settle(D, D)
    assert (cc.outcome, cc.price_multiplier, cc.buyer_trust_delta, cc.seller_trust_delta) == (
        TradeOutcome.FAIR, 1.0, 0.08, 0.08)
    # Seller defects: buyer pays +35% surplus, victim (buyer) loses 0.25 trust.
    assert (cd.outcome, cd.price_multiplier, cd.buyer_trust_delta, cd.seller_trust_delta) == (
        TradeOutcome.SELLER_DEFECTED, pytest.approx(1.35), -0.25, 0.0)
    # Buyer defects: seller is stiffed 35%, victim (seller) loses 0.25 trust.
    assert (dc.outcome, dc.price_multiplier, dc.buyer_trust_delta, dc.seller_trust_delta) == (
        TradeOutcome.BUYER_DEFECTED, pytest.approx(0.65), 0.0, -0.25)
    assert (dd.outcome, dd.price_multiplier, dd.buyer_trust_delta, dd.seller_trust_delta) == (
        TradeOutcome.DEADLOCK, None, -0.15, -0.15)


def test_choose_move_is_deterministic_and_consumes_two_draws():
    r1, r2 = random.Random(7), random.Random(7)
    moves1 = [gt.choose_move(view(greed=0.6), r1) for _ in range(50)]
    moves2 = [gt.choose_move(view(greed=0.6), r2) for _ in range(50)]
    assert moves1 == moves2
    r3, r4 = random.Random(1), random.Random(1)
    gt.choose_move(view(opponent_last=D), r3)
    r4.random(), r4.random()
    assert r3.random() == r4.random()


def defect_rate(v: gt.PlayerView, n: int = 2000) -> float:
    rng = random.Random(0)
    return sum(gt.choose_move(v, rng) is D for _ in range(n)) / n


def test_trusting_generous_players_cooperate():
    assert defect_rate(view(greed=0.1, urgency=0.1, trust=0.6)) == 0.0


def test_greed_urgency_and_distrust_raise_defection():
    low = defect_rate(view(greed=0.2, urgency=0.2, trust=0.2))
    high = defect_rate(view(greed=0.9, urgency=0.9, trust=-0.5))
    assert high > low + 0.4


def test_tit_for_tat_retaliates_but_forgives_sometimes():
    retaliation = defect_rate(view(greed=0.8, trust=-0.5, opponent_last=D))
    after_coop = defect_rate(view(greed=0.8, trust=-0.5, opponent_last=C))
    assert retaliation > after_coop
    assert 0.0 < 1 - retaliation  # forgiveness keeps the door open
    assert gt.forgiveness(view(trust=0.8, greed=0.1)) > gt.forgiveness(view(trust=-0.8, greed=0.9))
