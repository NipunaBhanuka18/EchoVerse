from app.engine.map_grid import HEIGHT, HOMES, WIDTH, MapGrid
from app.schemas.world import ZoneName


def test_grid_dimensions_and_zones():
    g = MapGrid()
    assert (g.width, g.height) == (24, 16) == (WIDTH, HEIGHT)
    for zone in ZoneName:
        assert g.zone_tiles(zone), f"{zone} has no walkable tiles"
    assert len(HOMES) == 16 and all(g.walkable(h) for h in HOMES)


def test_trivial_and_adjacent_paths():
    g = MapGrid()
    assert g.astar((7, 5), (7, 5)) == [(7, 5)]
    assert g.astar((7, 5), (8, 5)) == [(7, 5), (8, 5)]


def test_path_is_contiguous_walkable_and_endpoints_correct():
    g = MapGrid()
    p = g.astar((1, 13), (20, 2))
    assert p[0] == (1, 13) and p[-1] == (20, 2)
    for a, b in zip(p, p[1:]):
        assert abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1
        assert g.walkable(b)


def test_astar_is_deterministic():
    g1, g2 = MapGrid(), MapGrid()
    for start, goal in [((1, 13), (20, 2)), ((21, 15), (0, 0)), ((10, 8), (18, 9))]:
        runs = {tuple(g1.astar(start, goal)) for _ in range(5)} | {tuple(g2.astar(start, goal))}
        assert len(runs) == 1


def test_path_avoids_water_and_obstacles():
    g = MapGrid()
    # Straight line along row 1 would cross the pond (x=9..13).
    p = g.astar((8, 1), (14, 1))
    assert p and all(g.code(t) not in "wtk" for t in p)
    assert len(p) > 7  # had to detour


def test_blocked_or_out_of_bounds_returns_empty():
    g = MapGrid()
    assert g.astar((0, 0), (10, 1)) == []  # goal is water
    assert g.astar((10, 1), (0, 0)) == []  # start is water
    assert g.astar((0, 0), (99, 99)) == []


def test_unreachable_enclosed_goal():
    g = MapGrid()
    # Wall off (3,3) completely.
    for x, y in [(2, 3), (4, 3), (3, 2), (3, 4)]:
        g.tiles[y][x] = "k"
    assert g.astar((0, 0), (3, 3)) == []


def test_astar_is_cost_optimal_on_uniform_terrain():
    g = MapGrid()
    g.tiles = [["r"] * g.width for _ in range(g.height)]
    p = g.astar((0, 0), (5, 7))
    assert len(p) - 1 == 12  # Manhattan distance


def test_astar_prefers_cheaper_roads():
    g = MapGrid()
    # Row 5 is a road; grass costs 1.4. Going (0,6)->(14,6) should hop onto the road.
    p = g.astar((0, 6), (14, 6))
    road_steps = sum(1 for t in p if g.code(t) == "r")
    assert road_steps >= 10
    assert g.path_cost(p) < 14 * 1.4
