"""Scientific instrumentation: run counters and ablation switches.

Counters never influence the simulation (they are written, never read, by the
tick), so instrumenting a run cannot change its trajectory. They are checkpointed
with the world so a time-travel restore also restores the statistics.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

DEPRIVATION_HUNGER = 80.0  # an agent-tick at or above this hunger counts as food-deprived


@dataclass(frozen=True, slots=True)
class Ablation:
    """Which layers of the neuro-symbolic stack are switched on (default: all).

    * ``bdi=False``: a myopic utility maximiser. Perfect price information (no
      belief model) and re-deliberation every tick (no intention commitment).
    * ``bargaining=False``: no repeated-PD bargaining; every purchase is a plain
      market-stall purchase (so trust never moves through trade).
    * ``cognition=False``: no gated cognition at all (no encounters, betrayal
      accusations, shock reactions or boycott bulletins, not even the mock brain).
    """

    bdi: bool = True
    bargaining: bool = True
    cognition: bool = True


FULL = Ablation()


@dataclass(slots=True)
class EngineStats:
    agent_ticks: int = 0
    deprived_agent_ticks: int = 0
    belief_error_sum: float = 0.0
    deliberations: int = 0
    intentions_adopted: int = 0
    intentions_nudged: int = 0
    intentions_completed: int = 0
    intentions_failed: int = 0
    intentions_abandoned: int = 0
    trade_attempts: int = 0
    trade_successes: int = 0
    cognition_requests: int = 0
    reconsider_reasons: Counter[str] = field(default_factory=Counter)

    # ── Derived rates (None when undefined) ──────────────────────────────────
    @property
    def food_deprivation_rate(self) -> float | None:
        return self.deprived_agent_ticks / self.agent_ticks if self.agent_ticks else None

    @property
    def mean_belief_error(self) -> float | None:
        return self.belief_error_sum / self.agent_ticks if self.agent_ticks else None

    @property
    def intention_completion_rate(self) -> float | None:
        """Closed intentions that were achieved: reached "done", or were superseded only
        after execution reached their final durative step. Abandoned = dropped earlier."""
        closed = self.intentions_completed + self.intentions_failed + self.intentions_abandoned
        return self.intentions_completed / closed if closed else None

    @property
    def intention_nudge_rate(self) -> float | None:
        return self.intentions_nudged / self.intentions_adopted if self.intentions_adopted else None

    @property
    def trade_success_rate(self) -> float | None:
        return self.trade_successes / self.trade_attempts if self.trade_attempts else None

    @property
    def r_avoid(self) -> float | None:
        """Share of agent-ticks that did NOT need a cognition request."""
        return 1.0 - self.cognition_requests / self.agent_ticks if self.agent_ticks else None
