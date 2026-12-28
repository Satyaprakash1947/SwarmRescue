"""Occupancy grid, A* path planning, and simulated 2D LiDAR ray casting."""

import heapq
import math
from typing import Iterable

UNKNOWN = -1
FREE = 0
OBSTACLE = 1
DYNAMIC_OBSTACLE = 2
BASE = 3

BLOCKED_CELLS = {OBSTACLE, DYNAMIC_OBSTACLE}


def in_bounds(x: int, y: int, width: int, height: int) -> bool:
    return 0 <= x < width and 0 <= y < height


def astar_path(
    grid: list[list[int]],
    start: tuple[int, int],
    goal: tuple[int, int],
    avoid_unknown: bool = False,
) -> list[tuple[int, int]]:
    """Compute a 4-connected A* path on an occupancy grid from start to goal.

    Returns a list of (x, y) cells including start and goal, or [] if unreachable.
    """
    height = len(grid)
    width = len(grid[0]) if height else 0
    if not (in_bounds(*start, width, height) and in_bounds(*goal, width, height)):
        return []
    if grid[goal[1]][goal[0]] in BLOCKED_CELLS:
        return []
    if start == goal:
        return [start]

    def heuristic(a: tuple[int, int], b: tuple[int, int]) -> float:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    open_heap: list[tuple[float, int, tuple[int, int]]] = []
    counter = 0
    heapq.heappush(open_heap, (heuristic(start, goal), counter, start))
    came_from: dict[tuple[int, int], tuple[int, int]] = {}
    g_score: dict[tuple[int, int], float] = {start: 0.0}
    closed: set[tuple[int, int]] = set()

    neighbors = ((1, 0), (-1, 0), (0, 1), (0, -1))

    while open_heap:
        _, _, current = heapq.heappop(open_heap)
        if current == goal:
            path = [current]
            while current in came_from:
                current = came_from[current]
                path.append(current)
            path.reverse()
            return path

        if current in closed:
            continue
        closed.add(current)

        cx, cy = current
        for dx, dy in neighbors:
            nx, ny = cx + dx, cy + dy
            if not in_bounds(nx, ny, width, height):
                continue
            cell = grid[ny][nx]
            if cell in BLOCKED_CELLS:
                continue
            if avoid_unknown and cell == UNKNOWN:
                continue

            step_cost = 1.2 if cell == UNKNOWN else 1.0
            tentative_g = g_score[current] + step_cost
            nxt = (nx, ny)
            if tentative_g < g_score.get(nxt, float("inf")):
                came_from[nxt] = current
                g_score[nxt] = tentative_g
                counter += 1
                f_score = tentative_g + heuristic(nxt, goal)
                heapq.heappush(open_heap, (f_score, counter, nxt))

    return []


def cast_lidar_rays(
    truth_grid: list[list[int]],
    known_grid: list[list[int]],
    origin: tuple[int, int],
    num_rays: int = 24,
    max_range: float = 6.0,
) -> tuple[list[dict], float, list[tuple[int, int]]]:
    """Cast 2D LiDAR rays from origin, updating known_grid and detecting obstacles.

    Returns (ray_hits, min_distance_m, newly_detected_dynamic_obstacles).
    """
    height = len(truth_grid)
    width = len(truth_grid[0]) if height else 0
    ox, oy = origin
    if in_bounds(ox, oy, width, height) and known_grid[oy][ox] == UNKNOWN:
        known_grid[oy][ox] = truth_grid[oy][ox]

    rays: list[dict] = []
    min_dist = max_range
    new_dynamic: list[tuple[int, int]] = []
    step_size = 0.25

    for i in range(num_rays):
        angle = (2.0 * math.pi * i) / num_rays
        dx = math.cos(angle)
        dy = math.sin(angle)
        hit_x = ox + dx * max_range
        hit_y = oy + dy * max_range
        hit_type = "CLEAR"
        dist = max_range

        steps = int(max_range / step_size)
        for s in range(1, steps + 1):
            d = s * step_size
            rx = int(round(ox + dx * d))
            ry = int(round(oy + dy * d))
            if not in_bounds(rx, ry, width, height):
                hit_x = ox + dx * d
                hit_y = oy + dy * d
                dist = d
                hit_type = "BOUNDARY"
                break

            truth_cell = truth_grid[ry][rx]
            prev_known = known_grid[ry][rx]
            known_grid[ry][rx] = truth_cell

            if truth_cell in BLOCKED_CELLS:
                hit_x = float(rx)
                hit_y = float(ry)
                dist = math.hypot(rx - ox, ry - oy)
                hit_type = "DYNAMIC_OBSTACLE" if truth_cell == DYNAMIC_OBSTACLE else "OBSTACLE"
                if truth_cell == DYNAMIC_OBSTACLE and prev_known != DYNAMIC_OBSTACLE:
                    new_dynamic.append((rx, ry))
                break

        if dist < min_dist:
            min_dist = dist
        rays.append(
            {
                "x1": ox,
                "y1": oy,
                "x2": round(hit_x, 2),
                "y2": round(hit_y, 2),
                "hit": hit_type,
            }
        )

    return rays, round(max(0.2, min_dist), 2), new_dynamic


def find_nearest_frontier(
    known_grid: list[list[int]],
    origin: tuple[int, int],
    exclude: Iterable[tuple[int, int]] = (),
) -> tuple[int, int] | None:
    """Find the closest UNKNOWN cell adjacent to a FREE/BASE cell."""
    height = len(known_grid)
    width = len(known_grid[0]) if height else 0
    excluded = set(exclude)
    best: tuple[int, int] | None = None
    best_dist = float("inf")

    for y in range(height):
        for x in range(width):
            if known_grid[y][x] != UNKNOWN or (x, y) in excluded:
                continue
            has_known_neighbor = any(
                in_bounds(x + dx, y + dy, width, height)
                and known_grid[y + dy][x + dx] in (FREE, BASE)
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
            )
            if not has_known_neighbor:
                continue
            d = abs(x - origin[0]) + abs(y - origin[1])
            if d < best_dist:
                best_dist = d
                best = (x, y)
    return best
