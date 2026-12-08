"""Cognitive Gatekeeper — the only door between the simulation and an LLM.

Contract:
* The 150 ms tick loop calls `try_encounter` / `submit` synchronously; they
  never await. Mock decisions resolve inline (deterministic, $0). Gemini
  decisions run as background tasks; results are picked up by `drain()` on a
  later tick.
* Cognition fires ONLY for (a) a proximity encounter whose pair is off its
  cooldown, or (b) a God Mode shock.
* A hard call budget and an in-flight cap bound spend. When either is hit the
  request degrades to the mock brain, so the town keeps talking for free.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Callable

from app.brain import mock_brain
from app.brain.situation import CognitionResult, Situation
from app.config import Settings
from app.schemas.world import CognitionMeter

log = logging.getLogger("echoverse.brain")

AGENT_COOLDOWN_S = 8.0  # one agent can't start conversations back-to-back
_SECRETS = re.compile(r"AIza[0-9A-Za-z_\-]{20,}|(key=)[^&\s'\"]+")


def _redact(msg: str) -> str:
    return _SECRETS.sub(lambda m: (m.group(1) or "") + "<redacted>", msg)[:240]


class CognitiveGatekeeper:
    def __init__(
        self,
        settings: Settings,
        clock: Callable[[], float] = time.monotonic,
        gemini: object | None = None,
    ) -> None:
        self.settings = settings
        self._clock = clock
        self._pair_last: dict[tuple[str, str], float] = {}
        self._agent_last: dict[str, float] = {}
        self._results: list[CognitionResult] = []
        self._tasks: set[asyncio.Task[None]] = set()
        self._thinking: dict[asyncio.Task[None], str] = {}

        self.fallback_reason: str | None = None
        self.last_error: str | None = None
        self._gemini = gemini
        if settings.brain_mode == "gemini" and self._gemini is None:
            if not settings.gemini_api_key:
                self.fallback_reason = "GEMINI_API_KEY not set — running mock brain"
                log.warning(self.fallback_reason)
            else:
                from app.brain.gemini_brain import GeminiBrain

                self._gemini = GeminiBrain(settings.gemini_api_key, settings.llm_timeout_s)

        # Meter (survives world resets: real money spent stays spent).
        self.llm_calls = 0
        self.llm_errors = 0
        self.mock_decisions = 0
        self.prompt_tokens = 0
        self.output_tokens = 0
        self.cost_usd = 0.0
        self.gated_cooldown = 0
        self.gated_budget = 0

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
        if last is not None and now - last < self.settings.encounter_cooldown_s:
            if newly_met:
                self.gated_cooldown += 1
            return False
        for agent in (a, b):
            t = self._agent_last.get(agent)
            if t is not None and now - t < AGENT_COOLDOWN_S:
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
        if last is not None and now - last < self.settings.encounter_cooldown_s:
            self.gated_cooldown += 1
            return False
        self._pair_last[key] = now
        self._agent_last[victim] = now
        return True

    def reset_cooldowns(self) -> None:
        self._pair_last.clear()
        self._agent_last.clear()
        self._results.clear()

    # ── Dispatch ─────────────────────────────────────────────────────────────
    def submit(self, situation: Situation, *, smart: bool = False) -> None:
        if not self.live:
            self._resolve_mock(situation)
            return
        if self.llm_calls + len(self._tasks) >= self.settings.llm_call_budget:
            self.gated_budget += 1
            self._resolve_mock(situation)
            return
        if len(self._tasks) >= self.settings.llm_max_inflight:
            self._resolve_mock(situation)
            return
        task = asyncio.get_running_loop().create_task(self._resolve_llm(situation, smart))
        self._tasks.add(task)
        self._thinking[task] = situation.speaker_id
        task.add_done_callback(self._forget_task)

    def _forget_task(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        self._thinking.pop(task, None)

    def _resolve_mock(self, s: Situation) -> None:
        self.mock_decisions += 1
        self._results.append(CognitionResult(situation=s, decision=mock_brain.decide(s), source="mock"))

    async def _resolve_llm(self, s: Situation, smart: bool) -> None:
        cfg = self.settings
        model = cfg.gemini_model_smart if smart else cfg.gemini_model_fast
        try:
            reply = await self._gemini.decide(s, model)  # type: ignore[union-attr]
        except Exception as exc:  # network, quota, schema violation…
            self.llm_errors += 1
            self.llm_calls += 1  # a failed call may still be billed; count it against budget
            self.last_error = _redact(f"{type(exc).__name__}: {exc}")
            log.warning("Gemini call failed (%s); using mock decision", self.last_error)
            self._resolve_mock(s)
            return
        self.llm_calls += 1
        self.prompt_tokens += reply.prompt_tokens
        self.output_tokens += reply.output_tokens
        p_in, p_out = (cfg.price_smart_in, cfg.price_smart_out) if smart else (cfg.price_fast_in, cfg.price_fast_out)
        self.cost_usd += (reply.prompt_tokens * p_in + reply.output_tokens * p_out) / 1_000_000
        self._results.append(
            CognitionResult(situation=s, decision=reply.decision, source="gemini", model=model)
        )

    def drain(self) -> list[CognitionResult]:
        out, self._results = self._results, []
        return out

    # ── Telemetry / lifecycle ────────────────────────────────────────────────
    def meter(self) -> CognitionMeter:
        cfg = self.settings
        return CognitionMeter(
            brain_mode=cfg.brain_mode,
            effective_mode="gemini" if self.live else "mock",
            fallback_reason=self.fallback_reason,
            model_fast=cfg.gemini_model_fast,
            model_smart=cfg.gemini_model_smart,
            llm_calls_count=self.llm_calls,
            llm_errors=self.llm_errors,
            mock_decisions_count=self.mock_decisions,
            prompt_tokens=self.prompt_tokens,
            output_tokens=self.output_tokens,
            estimated_cost_usd=round(self.cost_usd, 6),
            call_budget=cfg.llm_call_budget,
            calls_remaining=max(0, cfg.llm_call_budget - self.llm_calls),
            inflight=len(self._tasks),
            gated_by_cooldown=self.gated_cooldown,
            gated_by_budget=self.gated_budget,
            thinking=sorted(set(self._thinking.values())),
            last_error=self.last_error,
        )

    async def aclose(self) -> None:
        for t in list(self._tasks):
            t.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._gemini is not None and hasattr(self._gemini, "aclose"):
            await self._gemini.aclose()  # type: ignore[union-attr]
