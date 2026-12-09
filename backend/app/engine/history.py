"""Time-travel: an in-memory ring buffer of hourly world checkpoints.

Every simulated game hour the engine captures a `Checkpoint` — everything
needed to resume the world bit-for-bit (agents, engine runtime, economy, both
RNG streams, logs, rumors, shocks, boycotts). The buffer holds the most recent
`HISTORY_CAPACITY` hours (10 game days); older checkpoints fall off the end.

Forking: restoring a checkpoint discards every later checkpoint and marker —
that future never happened — and records a `fork` marker in their place.

Cost: logs (posts, trades, conversations, market points) are immutable Pydantic
objects, so a checkpoint stores *references* to them (a tuple of pointers);
only the small mutable state (16 agents, runtimes, economy, rumors) is copied.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from app.schemas.world import HistoryFrame, HistoryTimeline, TimelineMarker

HISTORY_CAPACITY = 240  # hourly checkpoints = 10 game days
MAX_MARKERS = 600


@dataclass(frozen=True, slots=True)
class Checkpoint:
    tick: int
    frame: HistoryFrame
    state: dict[str, Any]  # engine-owned; deep-copied on capture and again on restore


class Timeline:
    def __init__(self, capacity: int = HISTORY_CAPACITY) -> None:
        self.capacity = capacity
        self._checkpoints: deque[Checkpoint] = deque(maxlen=capacity)
        self._markers: deque[TimelineMarker] = deque(maxlen=MAX_MARKERS)

    def __len__(self) -> int:
        return len(self._checkpoints)

    def clear(self) -> None:
        self._checkpoints.clear()
        self._markers.clear()

    def record(self, cp: Checkpoint) -> None:
        if self._checkpoints and self._checkpoints[-1].tick == cp.tick:
            self._checkpoints.pop()  # re-recording the same tick (e.g. right after a fork)
        self._checkpoints.append(cp)

    def mark(self, marker: TimelineMarker) -> None:
        self._markers.append(marker)

    def get(self, tick: int) -> Checkpoint | None:
        return next((cp for cp in self._checkpoints if cp.tick == tick), None)

    @property
    def ticks(self) -> list[int]:
        return [cp.tick for cp in self._checkpoints]

    def truncate_after(self, tick: int) -> int:
        """Drop the abandoned future. Returns how many checkpoints were discarded."""
        dropped = 0
        while self._checkpoints and self._checkpoints[-1].tick > tick:
            self._checkpoints.pop()
            dropped += 1
        while self._markers and self._markers[-1].tick > tick:
            self._markers.pop()
        return dropped

    def to_schema(self, live_tick: int) -> HistoryTimeline:
        oldest = self._checkpoints[0].tick if self._checkpoints else live_tick
        return HistoryTimeline(
            live_tick=live_tick,
            capacity=self.capacity,
            frames=[cp.frame for cp in self._checkpoints],
            markers=[m for m in self._markers if m.tick >= oldest],
        )
