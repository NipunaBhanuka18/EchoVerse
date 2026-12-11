"""Per-visitor isolated worlds.

Every browser session (a client-generated `X-Session-Id` header, or `?session_id=`
on the SSE stream; "default" when omitted) gets its own `WorldEngine`, so one
visitor's speed, pause, residents and God Mode never touch anyone else's town.

* New worlds are **clones of one pre-warmed template** (a ~10 ms deep copy) rather
  than a fresh 1-day warm-up (~1.3 s of blocking CPU), so opening a session never
  stalls the others. A clone is bit-identical to a fresh engine from the same seed.
* A world only ticks while someone is watching its stream.
* At most `max_sessions` live at once (least-recently-active evicted first) and any
  world idle for `idle_ttl_s` with no viewer is dropped by a background sweeper.
* All worlds share one `CognitionLedger`: the LLM call budget, in-flight cap and
  meter are process-wide, so public traffic can't exceed the API limits.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import logging
import re
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

from app.brain.gatekeeper import CognitionLedger, CognitiveGatekeeper
from app.config import Settings
from app.engine.simulation import WorldEngine

log = logging.getLogger("echoverse.sessions")

DEFAULT_SESSION = "default"
SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_SESSIONS = 25
IDLE_TTL_S = 10 * 60.0
SWEEP_EVERY_S = 30.0


@dataclass(slots=True)
class Session:
    engine: WorldEngine
    last_active: float


class SessionManager:
    def __init__(
        self,
        settings: Settings,
        *,
        autostart: bool = True,
        max_sessions: int = MAX_SESSIONS,
        idle_ttl_s: float = IDLE_TTL_S,
        clock: Callable[[], float] = time.monotonic,
        ledger: CognitionLedger | None = None,
    ) -> None:
        self.settings = settings
        self.autostart = autostart
        self.max_sessions = max_sessions
        self.idle_ttl_s = idle_ttl_s
        self._clock = clock
        self.ledger = ledger or CognitionLedger(settings)
        self._sessions: OrderedDict[str, Session] = OrderedDict()  # LRU order: oldest first
        self._template: WorldEngine | None = None
        self._closing: set[asyncio.Task[None]] = set()
        self._sweeper: asyncio.Task[None] | None = None
        self.evicted = 0
        self.expired = 0

    # ── Template ─────────────────────────────────────────────────────────────
    def _template_engine(self) -> WorldEngine:
        """Built once (the only full warm-up), never ticks, never touches the ledger."""
        if self._template is None:
            s = self.settings
            gk = CognitiveGatekeeper(s, ledger=self.ledger)
            tpl = WorldEngine(gk, seed=s.sim_seed, tick_interval_ms=s.tick_interval_ms, warmup_ticks=s.warmup_ticks)
            tpl._pristine = tpl.pristine_state()
            self._template = tpl
        return self._template

    def _clone(self) -> WorldEngine:
        tpl = self._template_engine()
        gk = CognitiveGatekeeper(self.settings, ledger=self.ledger)
        assert tpl._pristine is not None
        # Share the immutable bits (grid, pristine snapshot); give the copy its own gatekeeper.
        memo = {id(tpl.gatekeeper): gk, id(tpl.grid): tpl.grid, id(tpl._pristine): tpl._pristine}
        engine = copy.deepcopy(tpl, memo)
        engine.run_unwatched = False
        return engine

    # ── Lookup ───────────────────────────────────────────────────────────────
    async def get(self, session_id: str) -> WorldEngine:
        """This session's world (created on first use). Raises ValueError on a malformed id."""
        if not SESSION_ID.match(session_id):
            raise ValueError("session id must be 1–64 characters of A–Z, a–z, 0–9, _ or -")
        now = self._clock()
        s = self._sessions.get(session_id)
        if s is not None:
            s.last_active = now
            self._sessions.move_to_end(session_id)
            return s.engine
        self._expire(now)
        while len(self._sessions) >= self.max_sessions:
            self._evict_one()
        engine = self._clone()
        self._sessions[session_id] = Session(engine, now)  # registered before any await
        if self.autostart:
            await engine.start()
        log.info("session %s opened (%d active)", session_id[:8], len(self._sessions))
        return engine

    def peek(self, session_id: str = DEFAULT_SESSION) -> WorldEngine | None:
        s = self._sessions.get(session_id)
        return s.engine if s else None

    def __len__(self) -> int:
        return len(self._sessions)

    def __contains__(self, session_id: object) -> bool:
        return session_id in self._sessions

    # ── Eviction & expiry ────────────────────────────────────────────────────
    def _evict_one(self) -> None:
        """Drop the least-recently-active world, preferring one nobody is watching."""
        victim = next((k for k, s in self._sessions.items() if not s.engine._subscribers), None)
        if victim is None:
            victim = next(iter(self._sessions))
        self._drop(victim)
        self.evicted += 1

    def _expire(self, now: float) -> None:
        for sid, s in list(self._sessions.items()):
            if s.engine._subscribers:  # someone is watching: that's activity
                s.last_active = now
            elif now - s.last_active > self.idle_ttl_s:
                self._drop(sid)
                self.expired += 1

    def _drop(self, sid: str) -> None:
        s = self._sessions.pop(sid)
        s.engine.close_streams()
        task = asyncio.get_running_loop().create_task(self._close(s.engine))
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)
        log.info("session %s closed (%d active)", sid[:8], len(self._sessions))

    @staticmethod
    async def _close(engine: WorldEngine) -> None:
        await engine.stop()
        await engine.gatekeeper.aclose()

    # ── Lifecycle ────────────────────────────────────────────────────────────
    async def start(self) -> None:
        self._template_engine()
        if self._sweeper is None:
            self._sweeper = asyncio.create_task(self._sweep(), name="session-sweeper")

    async def _sweep(self) -> None:
        while True:
            await asyncio.sleep(SWEEP_EVERY_S)
            self._expire(self._clock())

    async def aclose(self) -> None:
        if self._sweeper is not None:
            self._sweeper.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._sweeper
        for sid in list(self._sessions):
            self._drop(sid)
        if self._closing:
            await asyncio.gather(*self._closing, return_exceptions=True)
        await self.ledger.aclose()
