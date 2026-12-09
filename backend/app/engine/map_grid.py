"""24x16 town tile grid with named zones and deterministic pure-Python A*."""

from __future__ import annotations

import heapq
from collections.abc import Iterable
from dataclasses import dataclass, field

from app.schemas.world import TownMap, ZoneName, ZoneRect

Tile = tuple[int, int]

WIDTH, HEIGHT = 24, 16

# Terrain codes → (label, movement cost or None if impassable)
TERRAIN: dict[str, tuple[str, float | None]] = {
    "g": ("grass", 1.4),
    "r": ("road", 1.0),
    "w": ("water", None),
    "t": ("tree", None),
    "k": ("rock", None),
    "F": ("farm", 1.2),
    "M": ("mine", 1.2),
    "K": ("market", 1.0),
    "S": ("square", 1.0),
    "R": ("residential", 1.1),
    "h": ("home", 1.0),
}

ZONE_CODE: dict[ZoneName, str] = {
    ZoneName.FARM: "F",
    ZoneName.MINE: "M",
    ZoneName.MARKET: "K",
    ZoneName.TOWN_SQUARE: "S",
    ZoneName.RESIDENTIAL: "R",
}

ZONES: list[ZoneRect] = [
    ZoneRect(name=ZoneName.FARM, x=0, y=0, w=7, h=5),
    ZoneRect(name=ZoneName.MINE, x=17, y=0, w=7, h=5),
    ZoneRect(name=ZoneName.TOWN_SQUARE, x=8, y=7, w=7, h=4),
    ZoneRect(name=ZoneName.MARKET, x=16, y=7, w=7, h=4),
    ZoneRect(name=ZoneName.RESIDENTIAL, x=0, y=7, w=7, h=4),
    ZoneRect(name=ZoneName.RESIDENTIAL, x=0, y=12, w=24, h=4),
]

HOMES: list[Tile] = [
    (1, 8), (4, 8), (1, 10), (4, 10),
    (1, 13), (4, 13), (10, 13), (13, 13), (18, 13), (21, 13),
    (1, 15), (4, 15), (10, 15), (13, 15), (18, 15), (21, 15),
]

_BLOCKERS: dict[str, list[Tile]] = {
    "w": [(x, y) for x in range(9, 13) for y in range(0, 3)] + [(13, 1)],
    "t": [(14, 3), (10, 4), (12, 4), (23, 7), (8, 12), (15, 14), (6, 14)],
    "k": [(16, 1), (16, 2), (16, 3)],
}


def _build_tiles() -> list[list[str]]:
    rows = [["g"] * WIDTH for _ in range(HEIGHT)]
    for z in ZONES:
        for y in range(z.y, z.y + z.h):
            for x in range(z.x, z.x + z.w):
                rows[y][x] = ZONE_CODE[z.name]
    for y in (5, 11):
        for x in range(WIDTH):
            rows[y][x] = "r"
    for x in (7, 15):
        for y in range(HEIGHT):
            rows[y][x] = "r"
    for code, tiles in _BLOCKERS.items():
        for x, y in tiles:
            rows[y][x] = code
    for x, y in HOMES:
        rows[y][x] = "h"
    return rows


@dataclass(frozen=True, slots=True)
class SearchTrace:
    path: list[Tile]
    explored: list[Tile]  # expansion order
    frontier: list[Tile]  # still queued when the goal was reached


@dataclass(slots=True)
class MapGrid:
    width: int = WIDTH
    height: int = HEIGHT
    tiles: list[list[str]] = field(default_factory=_build_tiles)

    # ── Queries ──────────────────────────────────────────────────────────────
    def in_bounds(self, t: Tile) -> bool:
        return 0 <= t[0] < self.width and 0 <= t[1] < self.height

    def code(self, t: Tile) -> str:
        return self.tiles[t[1]][t[0]]

    def cost(self, t: Tile) -> float | None:
        return TERRAIN[self.code(t)][1]

    def walkable(self, t: Tile) -> bool:
        return self.in_bounds(t) and self.cost(t) is not None

    def zone_at(self, t: Tile) -> ZoneName | None:
        for z in ZONES:
            if z.x <= t[0] < z.x + z.w and z.y <= t[1] < z.y + z.h:
                return z.name
        return None

    def zone_tiles(self, name: ZoneName) -> list[Tile]:
        out: list[Tile] = []
        for z in ZONES:
            if z.name is not name:
                continue
            out.extend(
                (x, y)
                for y in range(z.y, z.y + z.h)
                for x in range(z.x, z.x + z.w)
                if self.walkable((x, y))
            )
        return out

    def neighbors(self, t: Tile) -> Iterable[Tile]:
        x, y = t
        # Fixed order → deterministic tie-breaking.
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (x + dx, y + dy)
            if self.walkable(n):
                yield n

    # ── Pathfinding ──────────────────────────────────────────────────────────
    def astar(self, start: Tile, goal: Tile) -> list[Tile]:
        """Weighted 4-connected A*. Returns the path including `start` and
        `goal`, or `[]` if unreachable. Fully deterministic: identical inputs
        always yield the identical path."""
        return self.astar_trace(start, goal).path

    def astar_trace(self, start: Tile, goal: Tile) -> SearchTrace:
        """A* that also reports its internals (for the X-Ray view): tiles
        expanded in order (`explored`) and those still queued at the end
        (`frontier`). Pure — reads only the immutable grid."""
        if not (self.walkable(start) and self.walkable(goal)):
            return SearchTrace([], [], [])
        if start == goal:
            return SearchTrace([start], [start], [])

        def h(t: Tile) -> float:  # admissible: min terrain cost is 1.0
            return abs(t[0] - goal[0]) + abs(t[1] - goal[1])

        counter = 0
        frontier: list[tuple[float, float, int, Tile]] = [(h(start), 0.0, counter, start)]
        came_from: dict[Tile, Tile] = {}
        g_score: dict[Tile, float] = {start: 0.0}
        closed: set[Tile] = set()
        explored: list[Tile] = []

        while frontier:
            _, g, _, current = heapq.heappop(frontier)
            if current == goal:
                path = [current]
                while current in came_from:
                    current = came_from[current]
                    path.append(current)
                path.reverse()
                queued = sorted({t for *_, t in frontier if t not in closed})
                return SearchTrace(path, explored, queued)
            if current in closed:
                continue
            closed.add(current)
            explored.append(current)
            for nxt in self.neighbors(current):
                step = self.cost(nxt)
                assert step is not None
                ng = g + step
                if ng < g_score.get(nxt, float("inf")):
                    g_score[nxt] = ng
                    came_from[nxt] = current
                    counter += 1
                    heapq.heappush(frontier, (ng + h(nxt), ng, counter, nxt))
        return SearchTrace([], explored, [])

    def path_cost(self, path: list[Tile]) -> float:
        return sum(self.cost(t) or 0.0 for t in path[1:])

    # ── Serialization ────────────────────────────────────────────────────────
    def to_schema(self) -> TownMap:
        return TownMap(
            width=self.width,
            height=self.height,
            tiles=["".join(r) for r in self.tiles],
            legend={k: v[0] for k, v in TERRAIN.items()},
            zones=list(ZONES),
            homes=list(HOMES),
        )
