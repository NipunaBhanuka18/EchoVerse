import pytest

from app.engine.economy import BREAD, ORE, Economy, compute_price, gini
from app.schemas.world import AgentRole


@pytest.mark.parametrize(
    ("base", "demand", "supply", "expected"),
    [
        (4.0, 40.0, 40.0, 4.0),     # balanced market → base price
        (4.0, 80.0, 40.0, 8.0),     # double demand → double price
        (4.0, 20.0, 40.0, 2.0),     # glut → half price
        (4.0, 10.0, 0.0, 40.0),     # zero supply clamps divisor to 1
        (4.0, 10.0, 0.5, 40.0),     # sub-unit supply also clamps to 1
    ],
)
def test_compute_price_formula(base, demand, supply, expected):
    assert compute_price(base, demand, supply) == pytest.approx(expected)


def test_scarcity_raises_target_price():
    e = Economy()
    before = e.target_price(BREAD)
    e.supply[BREAD] /= 4
    assert e.target_price(BREAD) > before * 3


def test_prices_ease_toward_target_and_stay_clamped():
    e = Economy()
    e.supply[BREAD] = 0
    for _ in range(2000):
        e.update_prices()
    assert e.prices[BREAD] == pytest.approx(25 * e.base_prices[BREAD], rel=1e-3)


def test_buy_moves_goods_money_and_demand():
    e = Economy()
    supply0, orders0, treasury0 = e.supply[BREAD], e.recent_orders[BREAD], e.treasury
    p = e.buy(BREAD, 2, wallet=1000)
    assert p.bought == 2
    assert e.supply[BREAD] == supply0 - 2
    assert e.recent_orders[BREAD] == orders0 + 2
    assert e.treasury == pytest.approx(treasury0 + p.cost)


def test_buy_limited_by_wallet_and_stock():
    e = Economy()
    price = e.prices[BREAD]
    assert e.buy(BREAD, 3, wallet=price * 1.5).bought == 1
    e.supply[BREAD] = 0.7
    p = e.buy(BREAD, 2, wallet=1000)
    assert p.bought == 0 and e.unmet[BREAD] == 2


def test_unmet_demand_pushes_price_up():
    e = Economy()
    base = e.target_price(BREAD)
    e.unmet[BREAD] = 10
    assert e.target_price(BREAD) > base


def test_wage_is_taxed_and_indexed_to_output_price():
    e = Economy()
    e.prices[BREAD] = e.base_prices[BREAD]
    net = e.pay_wage_tick(AgentRole.FARMER)
    assert net == pytest.approx(2.0 / 60 * (1 - e.tax_rate))
    e.prices[BREAD] = 2 * e.base_prices[BREAD]
    assert e.hourly_wage(AgentRole.FARMER) == pytest.approx(4.0)
    e.tax_rate = 0.25
    assert e.pay_wage_tick(AgentRole.GUARD) == pytest.approx(2.2 / 60 * 0.75)


def test_production_respects_shock_multiplier():
    e = Economy()
    e.prices[BREAD] = e.base_prices[BREAD]
    normal = e.produce(AgentRole.FARMER)
    e.productivity_mult[BREAD] = 0.5
    assert e.produce(AgentRole.FARMER) == pytest.approx(normal * 0.5)
    assert e.produce(AgentRole.GUARD) == 0.0


def test_money_supply_scales_bread_demand():
    e = Economy()
    d0 = e.demand(BREAD)
    e.set_money_factor(400, 100)  # 4x money → sqrt → 2x baseline
    assert e.demand(BREAD) > d0
    assert e.demand(ORE) == pytest.approx(Economy().demand(ORE))


def test_gini():
    assert gini([10, 10, 10, 10]) == pytest.approx(0.0)
    assert gini([0, 0, 0, 100]) == pytest.approx(0.75)
    assert gini([]) == 0.0
