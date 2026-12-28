"""Offline Phase 2 tests for A*, LiDAR ray casting, dynamic obstacles, and simulation."""

from fastapi.testclient import TestClient
from app.main import app
from app.simulation.grid import (
    DYNAMIC_OBSTACLE,
    FREE,
    OBSTACLE,
    UNKNOWN,
    astar_path,
    cast_lidar_rays,
)

client = TestClient(app)


def test_astar_avoids_obstacles() -> None:
    grid = [
        [FREE, FREE, FREE, FREE],
        [FREE, OBSTACLE, OBSTACLE, FREE],
        [FREE, FREE, FREE, FREE],
    ]
    path = astar_path(grid, (0, 1), (3, 1))
    assert path[0] == (0, 1)
    assert path[-1] == (3, 1)
    assert (1, 1) not in path
    assert (2, 1) not in path


def test_lidar_discovers_grid_and_dynamic_obstacle() -> None:
    truth = [
        [FREE, FREE, FREE, FREE, FREE],
        [FREE, FREE, DYNAMIC_OBSTACLE, FREE, FREE],
        [FREE, FREE, FREE, FREE, FREE],
    ]
    known = [[UNKNOWN for _ in range(5)] for _ in range(3)]
    rays, min_d, new_dyn = cast_lidar_rays(truth, known, (0, 1), num_rays=8, max_range=4.0)
    assert len(rays) == 8
    assert min_d > 0
    assert (2, 1) in new_dyn
    assert known[1][2] == DYNAMIC_OBSTACLE


def test_simulation_lifecycle_and_controls() -> None:
    reset = client.post("/api/v1/sim/reset").json()
    assert reset["tick"] == 0
    assert reset["running"] is False
    assert len(reset["robots"]) == 3

    started = client.post("/api/v1/sim/start").json()
    assert started["running"] is True
    assert started["tick"] == 1

    initial_bat = started["robots"][0]["battery_pct"]
    for _ in range(15):
        state = client.post("/api/v1/sim/step").json()

    assert state["tick"] == 16
    assert state["explored_pct"] > reset["explored_pct"]
    assert state["robots"][0]["battery_pct"] < initial_bat

    debris = client.post("/api/v1/sim/debris").json()
    assert debris["placed"] is not None

    paused = client.post("/api/v1/sim/pause").json()
    assert paused["running"] is False
