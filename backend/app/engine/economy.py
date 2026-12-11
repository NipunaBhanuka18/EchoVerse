"""Deterministic supply/demand economy.

Pricing law (per resource):

    price = base_price * (demand / max(supply, 1))

`demand` is a baseline (scaled by money supply and active shocks) plus a
decaying memory of recent orders and unmet (shortage) orders. The engine eases
the quoted price toward that target and clamps it to a sane band, so the town
inflates and deflates smoothly instead of jittering tick to tick.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from app.schemas.world import AgentRole, MarketPoint, MarketState, ResourceType

BREAD, ORE = ResourceType.BREAD, ResourceType.ORE

TICKS_PER_HOUR = 60

# Hourly base wages; farm/mine wages are indexed to their output price.
BASE_WAGES: dict[AgentRole, float] = {
    AgentRole.FARMER: 2.0,
    AgentRole.MINER: 2.4,
    AgentRole.MERCHANT: 1.0,
    AgentRole.GUARD: 2.2,
    AgentRole.JOURNALIST: 1.6,
}
# Units produced per working tick (≈ 12 bread / farmer / work-day).
PRODUCTION_PER_TICK: dict[AgentRole, tuple[ResourceType, float]] = {
    AgentRole.FARMER: (BREAD, 0.032),
    AgentRole.MINER: (ORE, 0.02),
}
MERCHANT_COMMISSION = 0.08
PRICE_EASING = 0.015
ORDER_DECAY = 0.998
UNMET_DECAY = 0.995
BREAD_SPOILAGE_PER_HOUR = 0.006
SUPPLY_ELASTICITY_BAND = (0.75, 1.4)
ORE_EXPORT_SHARE_PER_HOUR = 0.04


def compute_price(base_price: float, demand: float, supply: float) -> float:
    """The core pricing law — pure and deterministic."""
    return base_price * (demand / max(supply, 1.0))


def gini(values: Sequence[float]) -> float:
    """Wealth inequality (0 = perfectly equal, 1 = one agent holds everything)."""
    arr = np.sort(np.clip(np.asarray(values, dtype=float), 0.0, None))
    if arr.size == 0 or arr.sum() == 0:
        return 0.0
    n = arr.size
    idx = np.arange(1, n + 1)
    return float((2 * np.sum(idx * arr)) / (n * arr.sum()) - (n + 1) / n)


@dataclass(slots=True)
class Purchase:
    requested: int
    bought: int
    unit_price: float

    @property
    def cost(self) -> float:
        return round(self.bought * self.unit_price, 4)


@dataclass(slots=True)
class Economy:
    base_prices: dict[ResourceType, float] = field(
        default_factory=lambda: {BREAD: 4.0, ORE: 6.0}
    )
    baseline_demand: dict[ResourceType, float] = field(
        default_factory=lambda: {BREAD: 36.0, ORE: 30.0}
    )
    supply: dict[ResourceType, float] = field(default_factory=lambda: {BREAD: 40.0, ORE: 30.0})
    recent_orders: dict[ResourceType, float] = field(default_factory=lambda: {BREAD: 12.0, ORE: 0.0})
    unmet: dict[ResourceType, float] = field(default_factory=lambda: {BREAD: 0.0, ORE: 0.0})
    prices: dict[ResourceType, float] = field(default_factory=dict)
    tax_rate: float = 0.05
    treasury: float = 500.0

    # Shock modifiers (recomputed by the engine from active shocks).
    demand_mult: dict[ResourceType, float] = field(default_factory=lambda: {BREAD: 1.0, ORE: 1.0})
    productivity_mult: dict[ResourceType, float] = field(
        default_factory=lambda: {BREAD: 1.0, ORE: 1.0}
    )
    wage_mult: dict[AgentRole, float] = field(default_factory=lambda: dict.fromkeys(AgentRole, 1.0))

    money_factor: float = 1.0
    # Ore exports are the economy's only *exogenous* money source; every other flow is a
    # transfer between wallets and the treasury (see the conservation invariant).
    export_revenue_total: float = 0.0
    _hour_gdp: float = 0.0
    _gdp_hours: deque[float] = field(default_factory=lambda: deque(maxlen=24))
    _sales_this_tick: float = 0.0

    def __post_init__(self) -> None:
        if not self.prices:
            self.prices = {r: self.target_price(r) for r in ResourceType}

    # ── Pricing ──────────────────────────────────────────────────────────────
    def demand(self, r: ResourceType) -> float:
        base = self.baseline_demand[r] * self.demand_mult[r]
        if r is BREAD:
            base *= self.money_factor
        return base + self.recent_orders[r] + 2.0 * self.unmet[r]

    def target_price(self, r: ResourceType) -> float:
        raw = compute_price(self.base_prices[r], self.demand(r), self.supply[r])
        lo, hi = 0.25 * self.base_prices[r], 25.0 * self.base_prices[r]
        return min(max(raw, lo), hi)

    def update_prices(self) -> None:
        for r in ResourceType:
            tgt = self.target_price(r)
            self.prices[r] = round(self.prices[r] + PRICE_EASING * (tgt - self.prices[r]), 4)

    def set_money_factor(self, total_wallets: float, reference_wallets: float) -> None:
        # Sub-linear: doubling the money supply raises food demand by ~41%.
        ratio = max(total_wallets, 1.0) / max(reference_wallets, 1.0)
        self.money_factor = float(np.sqrt(ratio))

    # ── Flows ────────────────────────────────────────────────────────────────
    def produce(self, role: AgentRole) -> float:
        if role not in PRODUCTION_PER_TICK:
            return 0.0
        r, qty = PRODUCTION_PER_TICK[role]
        # Supply elasticity: producers push harder when their output is dear.
        incentive = np.sqrt(self.prices[r] / self.base_prices[r])
        qty *= self.productivity_mult[r] * float(np.clip(incentive, *SUPPLY_ELASTICITY_BAND))
        self.supply[r] += qty
        self._hour_gdp += qty * self.prices[r]
        return qty

    def hourly_wage(self, role: AgentRole) -> float:
        w = BASE_WAGES[role] * self.wage_mult[role]
        if role in PRODUCTION_PER_TICK:
            r = PRODUCTION_PER_TICK[role][0]
            w *= min(max(self.prices[r] / self.base_prices[r], 0.5), 4.0)
        return w

    def pay_wage_tick(self, role: AgentRole) -> float:
        """Net wage for one working tick; tax is retained by the treasury."""
        gross = self.hourly_wage(role) / TICKS_PER_HOUR
        tax = gross * self.tax_rate
        self.treasury -= gross - tax
        return gross - tax

    def buy(self, r: ResourceType, qty: int, wallet: float) -> Purchase:
        price = self.prices[r]
        self.recent_orders[r] += qty
        affordable = int(wallet // price) if price > 0 else qty
        available = int(self.supply[r])
        bought = max(0, min(qty, affordable, available))
        if bought < qty and available < qty:
            self.unmet[r] += qty - bought
        self.supply[r] -= bought
        p = Purchase(requested=qty, bought=bought, unit_price=price)
        self.treasury += p.cost
        self._hour_gdp += p.cost
        self._sales_this_tick += p.cost
        return p

    def note_unfilled(self, r: ResourceType, qty: int) -> None:
        """Demand that walked away without trading (e.g. a bargaining deadlock)."""
        self.recent_orders[r] += qty

    def grant(self, amount: float, wallet: float) -> float:
        """Sandbox transfer between the treasury and one resident: a stimulus
        (amount > 0) is paid by the treasury; a fine (amount < 0) is capped at
        what the resident holds and goes to the treasury. Returns the actual
        signed amount to add to the resident's wallet."""
        if amount < 0:
            amount = -min(-amount, max(wallet, 0.0))  # exact cap: a fine can't overdraw
        self.treasury -= amount  # the caller credits the wallet with this identical value
        return amount

    def absorb_estate(self, wallet: float) -> float:
        """A departing resident's whole wallet returns to the treasury (any sign, unrounded),
        so removing them leaves the conservation invariant untouched. Returns the amount moved;
        the caller drops the resident, whose wallet held this identical value."""
        self.treasury += wallet
        return wallet

    def take_merchant_commission(self, recipients: int = 1) -> float:
        """Commission on this tick's sales, paid out of the treasury. With no eligible
        merchant on duty the commission stays in the treasury (it used to be deducted
        and paid to nobody, silently destroying money)."""
        pool = self._sales_this_tick * MERCHANT_COMMISSION if recipients > 0 else 0.0
        self._sales_this_tick = 0.0
        self.treasury -= pool
        return pool

    def tick_decay(self) -> None:
        for r in ResourceType:
            self.recent_orders[r] *= ORDER_DECAY
            self.unmet[r] *= UNMET_DECAY

    def close_hour(self) -> None:
        """Hourly bookkeeping: spoilage, ore exports, GDP ring buffer."""
        self.supply[BREAD] *= 1.0 - BREAD_SPOILAGE_PER_HOUR
        exported = min(
            self.supply[ORE],
            self.demand(ORE) * ORE_EXPORT_SHARE_PER_HOUR,
        )
        self.supply[ORE] -= exported
        revenue = exported * self.prices[ORE]
        self.treasury += revenue
        self.export_revenue_total += revenue
        self._hour_gdp += revenue
        self._gdp_hours.append(self._hour_gdp)
        self._hour_gdp = 0.0

    # ── Views ────────────────────────────────────────────────────────────────
    @property
    def gdp_24h(self) -> float:
        return float(sum(self._gdp_hours) + self._hour_gdp)

    def to_schema(self) -> MarketState:
        return MarketState(
            base_prices=dict(self.base_prices),
            prices={r: round(v, 3) for r, v in self.prices.items()},
            supply={r: round(v, 2) for r, v in self.supply.items()},
            demand={r: round(self.demand(r), 2) for r in ResourceType},
            tax_rate=self.tax_rate,
            treasury=round(self.treasury, 2),
            gdp_24h=round(self.gdp_24h, 2),
            unmet_demand={r: round(v, 2) for r, v in self.unmet.items()},
        )

    def point(self, tick: int, day: int, hour: int, wallets: Sequence[float]) -> MarketPoint:
        return MarketPoint(
            tick=tick,
            day=day,
            hour=hour,
            bread_price=round(self.prices[BREAD], 3),
            ore_price=round(self.prices[ORE], 3),
            gdp=round(self.gdp_24h, 2),
            money_supply=round(float(sum(wallets)), 2),
            gini=round(gini(wallets), 4),
        )
