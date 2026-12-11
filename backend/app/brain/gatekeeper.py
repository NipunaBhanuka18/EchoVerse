"""Cognitive Gatekeeper — the only door between the simulation and an LLM.

Contract:
* The 150 ms tick loop calls `try_encounter` / `submit` synchronously; they
  never await. Mock decisions resolve inline (deterministic, $0). Gemini
  decisions run as background tasks; results are picked up by `drain()` on a
  later tick.
* Cognition fires ONLY for (a) a proximity encounter whose pair is off its
  cooldown, (b) a market betrayal, (c) a God Mode shock, or (d) the single
  news bulletin announcing a new trade boycott.
* A hard call budget and an in-flight cap bound spend. When either is hit the
  request degrades to the mock brain, so the town keeps talking for free.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections import deque
from collections.abc import Callable

from app.brain import mock_brain
from app.brain.situation import CognitionResult, Situation
from app.config import Settings
from app.engine.bdi import OVERRIDE_GOAL
from app.schemas.world import CognitionMeter, CostComparison, LLMCallRecord, TelemetryReport

log = logging.getLogger("echoverse.brain")

AGENT_COOLDOWN_S = 8.0  # one agent can't start conversations back-to-back
MAX_CALL_RECORDS = 40
# Token footprint of one decision, measured live on gemini-3.5-flash-lite (243 in / 71 out).
# Used to price the naive every-tick baseline before any live call has been made.
REFERENCE_PROMPT_TOKENS = 250
REFERENCE_OUTPUT_TOKENS = 70
_SECRETS = re.compile(r"AIza[0-9A-Za-z_\-]{20,}|(key=)[^&\s'\"]+")


def _elapsed(now: float, last: float) -> float:
    """Seconds since `last`, quantized to 1 µs. Cooldowns are often exact multiples
    of the tick (30 s = 200 × 0.15 s), so raw float subtraction sits on a knife-edge:
    the same elapsed time computed from different absolute clock offsets (e.g. after
    a time-travel restore) could round either way. Quantizing makes it exact."""
    return round(now - last, 6)


def _redact(msg: str) -> str:
    return _SECRETS.sub(lambda m: (m.group(1) or "") + "<redacted>", msg)[:240]


class CognitionLedger:
    """Process-wide LLM spend: the Gemini client, the lifetime call budget, the in-flight cap
    and the meter. Every per-session world's gatekeeper shares one ledger, so public traffic
    across many isolated worlds can never exceed `LLM_CALL_BUDGET` / `LLM_MAX_INFLIGHT`."""

    def __init__(self, settings: Settings, gemini: object | None = None) -> None:
        self.settings = settings
        self.fallback_reason: str | None = None
        self.last_error: str | None = None
        self.gemini = gemini
        if settings.brain_mode == "gemini" and self.gemini is None:
            if not settings.gemini_api_key:
                self.fallback_reason = "GEMINI_API_KEY not set — running mock brain"
                log.warning(self.fallback_reason)
            else:
                from app.brain.gemini_brain import GeminiBrain

                self.gemini = GeminiBrain(settings.gemini_api_key, settings.llm_timeout_s)
        # Meter (survives world resets and sessions: real money spent stays spent).
        self.llm_calls = 0
        self.llm_errors = 0
        self.prompt_tokens = 0
        self.output_tokens = 0
        self.cost_usd = 0.0
        self.gated_budget = 0
        self.gated_inflight = 0
        self.tasks: set[asyncio.Task[None]] = set()  # in flight, across every session
        # (owner gatekeeper id, record): each world's telemetry lists only its own calls.
        self.call_log: deque[tuple[int, LLMCallRecord]] = deque(maxlen=MAX_CALL_RECORDS * 4)
        self.call_seq = 0

    async def aclose(self) -> None:
        for t in list(self.tasks):
            t.cancel()
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
        if self.gemini is not None and hasattr(self.gemini, "aclose"):
            await self.gemini.aclose()  # type: ignore[union-attr]


class CognitiveGatekeeper:
    def __init__(
        self,
        settings: Settings,
        clock: Callable[[], float] = time.monotonic,
        gemini: object | None = None,
        ledger: CognitionLedger | None = None,
    ) -> None:
        self.settings = settings
        self._clock = clock
        self._pair_last: dict[tuple[str, str], float] = {}
        self._agent_last: dict[str, float] = {}
        self._results: list[CognitionResult] = []
        self._tasks: set[asyncio.Task[None]] = set()  # this world's calls in flight
        self._thinking: dict[asyncio.Task[None], str] = {}
        # A standalone gatekeeper owns its ledger; session worlds share the manager's.
        self._owns_ledger = ledger is None
        self.ledger = ledger if ledger is not None else CognitionLedger(settings, gemini)
        self.mock_decisions = 0
        self.gated_cooldown = 0
        self.own_calls = 0  # this world's share of the shared spend (for its savings report)
        self.own_cost = 0.0

    # The shared meter, read through the gatekeeper (kept for callers and tests).
    @property
    def llm_calls(self) -> int:
        return self.ledger.llm_calls

    @property
    def llm_errors(self) -> int:
        return self.ledger.llm_errors

    @property
    def cost_usd(self) -> float:
        return self.ledger.cost_usd

    @property
    def last_error(self) -> str | None:
        return self.ledger.last_error

    @property
    def fallback_reason(self) -> str | None:
        return self.ledger.fallback_reason

    @property
    def _gemini(self) -> object | None:
        return self.ledger.gemini

    # ── Gating ───────────────────────────────────────────────────────────────
    @property
    def live(self) -> bool:
        return self.settings.brain_mode == "gemini" and self._gemini is not None

    @staticmethod
    def _pair(a: str, b: str) -> tuple[str, str]:
        return (a, b) if a < b else (b, a)

    def try_encounter(self, a: str, b: str, *, newly_met: bool) -> bool:
        """Claim the encounter slot for a pair if both cooldowns allow it."""
        now = self._clock()
        pair = self._pair(a, b)
        last = self._pair_last.get(pair)
        if last is not None and _elapsed(now, last) < self.settings.encounter_cooldown_s:
            if newly_met:
                self.gated_cooldown += 1
            return False
        for agent in (a, b):
            t = self._agent_last.get(agent)
            if t is not None and _elapsed(now, t) < AGENT_COOLDOWN_S:
                return False
        self._pair_last[pair] = now
        self._agent_last[a] = self._agent_last[b] = now
        return True

    def try_betrayal(self, victim: str, defector: str) -> bool:
        """A betrayal is dramatic enough to skip the per-agent cooldown, but the
        same pair can only blow up once per cooldown window."""
        now = self._clock()
        key = ("!" + victim, defector)
        last = self._pair_last.get(key)
        if last is not None and _elapsed(now, last) < self.settings.encounter_cooldown_s:
            self.gated_cooldown += 1
            return False
        self._pair_last[key] = now
        self._agent_last[victim] = now
        return True

    def export_state(self) -> dict[str, object]:
        """Cognition state that belongs to the *world* (for time-travel checkpoints):
        cooldowns as ages relative to now, plus decisions resolved but not yet drained.
        The meter is deliberately excluded: real money spent stays spent."""
        now = self._clock()
        return {
            "pair_age": {k: _elapsed(now, v) for k, v in self._pair_last.items()},
            "agent_age": {k: _elapsed(now, v) for k, v in self._agent_last.items()},
            "results": tuple(self._results),
        }

    def import_state(self, state: dict[str, object]) -> None:
        """Rebase checkpointed cooldown ages onto the current clock, so a replay sees
        exactly the cooldown situation the original timeline saw."""
        now = self._clock()
        self._pair_last = {k: now - age for k, age in state["pair_age"].items()}  # type: ignore[union-attr]
        self._agent_last = {k: now - age for k, age in state["agent_age"].items()}  # type: ignore[union-attr]
        self._results = list(state["results"])  # type: ignore[arg-type]

    def reset_cooldowns(self) -> None:
        self._pair_last.clear()
        self._agent_last.clear()
        self._results.clear()

    # ── Dispatch ─────────────────────────────────────────────────────────────
    def submit(self, situation: Situation, *, smart: bool = False) -> None:
        if not self.live:
            self._resolve_mock(situation)
            return
        led = self.ledger
        if led.llm_calls + len(led.tasks) >= self.settings.llm_call_budget:
            led.gated_budget += 1
            self._resolve_mock(situation)
            return
        if len(led.tasks) >= self.settings.llm_max_inflight:
            led.gated_inflight += 1
            self._resolve_mock(situation)
            return
        task = asyncio.get_running_loop().create_task(self._resolve_llm(situation, smart))
        self._tasks.add(task)
        led.tasks.add(task)
        self._thinking[task] = situation.speaker_id
        task.add_done_callback(self._forget_task)

    def _forget_task(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        self.ledger.tasks.discard(task)
        self._thinking.pop(task, None)

    def _resolve_mock(self, s: Situation) -> None:
        self.mock_decisions += 1
        self._results.append(CognitionResult(situation=s, decision=mock_brain.decide(s), source="mock"))

    async def _resolve_llm(self, s: Situation, smart: bool) -> None:
        cfg = self.settings
        model = cfg.gemini_model_smart if smart else cfg.gemini_model_fast
        started = self._clock()
        try:
            reply = await self._gemini.decide(s, model)  # type: ignore[union-attr]
        except Exception as exc:  # network, quota, schema violation…
            led = self.ledger
            led.llm_errors += 1
            led.llm_calls += 1  # a failed call may still be billed; count it against budget
            self.own_calls += 1
            led.last_error = _redact(f"{type(exc).__name__}: {exc}")
            log.warning("Gemini call failed (%s); using mock decision", led.last_error)
            self._log_call(s, model, smart, started, error=led.last_error)
            self._resolve_mock(s)
            return
        led = self.ledger
        led.llm_calls += 1
        self.own_calls += 1
        led.prompt_tokens += reply.prompt_tokens
        led.output_tokens += reply.output_tokens
        p_in, p_out = cfg.price_for(model)
        cost = (reply.prompt_tokens * p_in + reply.output_tokens * p_out) / 1_000_000
        led.cost_usd += cost
        self.own_cost += cost
        self._log_call(s, model, smart, started, reply=reply, cost=cost)
        self._results.append(
            CognitionResult(situation=s, decision=reply.decision, source="gemini", model=model)
        )

    def _log_call(self, s: Situation, model: str, smart: bool, started: float, *,
                  reply: object | None = None, cost: float = 0.0, error: str | None = None) -> None:
        self.ledger.call_seq += 1
        d = getattr(reply, "decision", None)
        self.ledger.call_log.append((id(self), LLMCallRecord(
            id=self.ledger.call_seq, tick=s.tick, day=s.day, hour=s.hour, trigger=s.kind,
            speaker_id=s.speaker_id, speaker_name=s.speaker_name, partner_name=s.partner_name,
            model=model, tier="smart" if smart else "fast", status="error" if error else "ok",
            latency_ms=round(max(0.0, self._clock() - started) * 1000, 1),
            prompt_tokens=getattr(reply, "prompt_tokens", 0), output_tokens=getattr(reply, "output_tokens", 0),
            cost_usd=round(cost, 6),
            action=d.action if d else None, trust_delta=d.trust_delta if d else None,
            nudged_goal=OVERRIDE_GOAL.get(d.action) if d else None,
            error=error,
        )))

    def drain(self) -> list[CognitionResult]:
        out, self._results = self._results, []
        return out

    # ── Telemetry / lifecycle ────────────────────────────────────────────────
    def meter(self) -> CognitionMeter:
        """The shared spend (budget is process-wide) plus this world's own activity."""
        cfg = self.settings
        led = self.ledger
        return CognitionMeter(
            brain_mode=cfg.brain_mode,
            effective_mode="gemini" if self.live else "mock",
            fallback_reason=self.fallback_reason,
            model_fast=cfg.gemini_model_fast,
            model_smart=cfg.gemini_model_smart,
            llm_calls_count=led.llm_calls,
            llm_errors=led.llm_errors,
            mock_decisions_count=self.mock_decisions,
            prompt_tokens=led.prompt_tokens,
            output_tokens=led.output_tokens,
            estimated_cost_usd=round(led.cost_usd, 6),
            call_budget=cfg.llm_call_budget,
            calls_remaining=max(0, cfg.llm_call_budget - led.llm_calls),
            inflight=len(led.tasks),
            gated_by_cooldown=self.gated_cooldown,
            gated_by_budget=led.gated_budget,
            gated_by_inflight=led.gated_inflight,
            thinking=sorted(set(self._thinking.values())),
            last_error=self.last_error,
        )

    def savings(self, engine_ticks: int, agents: int) -> CostComparison:
        """What a naive loop (one LLM call per agent per tick) would have cost."""
        cfg = self.settings
        naive_calls = engine_ticks * agents
        if self.own_calls and self.own_cost > 0:
            per_call, basis = self.own_cost / self.own_calls, "measured"
        else:
            p_in, p_out = cfg.price_for(cfg.gemini_model_fast)
            per_call = (REFERENCE_PROMPT_TOKENS * p_in + REFERENCE_OUTPUT_TOKENS * p_out) / 1_000_000
            basis = "reference"
        naive_cost = naive_calls * per_call
        requests = self.own_calls + self.mock_decisions
        return CostComparison(
            engine_ticks=engine_ticks, agents=agents, naive_calls=naive_calls,
            naive_cost_usd=round(naive_cost, 4), per_call_usd=round(per_call, 7), per_call_basis=basis,  # type: ignore[arg-type]
            cognition_requests=requests, live_calls=self.own_calls, actual_cost_usd=round(self.own_cost, 6),
            calls_avoided_pct=round(100 * (1 - requests / naive_calls), 3) if naive_calls else 100.0,
            cost_saved_pct=round(100 * (1 - self.own_cost / naive_cost), 3) if naive_cost else 100.0,
        )

    def telemetry(self, engine_ticks: int = 0, agents: int = 0) -> TelemetryReport:
        mine = [rec for owner, rec in self.ledger.call_log if owner == id(self)][-MAX_CALL_RECORDS:]
        return TelemetryReport(meter=self.meter(), calls=list(reversed(mine)),
                               savings=self.savings(engine_ticks, agents))

    async def aclose(self) -> None:
        """Cancel this world's calls. The shared Gemini client closes with its ledger."""
        for t in list(self._tasks):
            t.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._owns_ledger:
            await self.ledger.aclose()
