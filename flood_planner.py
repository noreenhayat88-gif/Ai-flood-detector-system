"""
AI Flood Escape and Safe Route Planner
======================================
A classical AI search project (no machine learning, no dataset needed).

A small town is modelled as a 2D grid. A river runs down the middle and the
water level rises over time. Flooded cells cost more to cross (hazard
penalty) and deep water is impassable. Only two raised bridges stay usable
for a while. The planner finds a route from the START (stranded person) to
the GOAL (safe shelter) and re-plans every time the water rises.

Algorithms: BFS, DFS, UCS, Greedy Best-First, A*
Data structures: 2D array (grid), deque (queue), list (stack),
                 heapq (priority queue), dict (came_from / cost_so_far), set

Run:
    python flood_planner.py          -> prints a comparison table
    python flood_planner.py --demo   -> opens the live Pygame demo (pip install pygame)
"""
import heapq
import sys
import time
from collections import deque

# ----------------------------------------------------------------------------
# 1. THE TOWN (2D arrays)
# ----------------------------------------------------------------------------
ROWS, COLS = 21, 29
START = (6, 0)          # (row, col) stranded person, west bank
GOAL = (12, 28)         # safe shelter on high ground, east bank
RIVER_COL = 14
BRIDGES = {4: 3.0, 16: 4.0}   # bridge row -> bridge height (higher = floods later)
BLOCK_DEPTH = 2.0             # water this deep (or more) cannot be crossed
LEVEL_MIN, LEVEL_MAX, LEVEL_STEP = 0.5, 5.75, 0.25
SEED = 7


def _hash(r, c, salt):
    """Tiny deterministic hash so the same town is generated every time."""
    h = ((r * 1000 + c + salt) * 2654435761) & 0xFFFFFFFF
    return (h >> 16) / 65536.0


class Town:
    def __init__(self, seed=SEED):
        self.building = [[False] * COLS for _ in range(ROWS)]
        self.elev = [[0.0] * COLS for _ in range(ROWS)]
        for r in range(ROWS):
            for c in range(COLS):
                d = abs(c - RIVER_COL)
                road = (r % 4 == 0) or (c % 4 == 0)
                if d <= 4:                               # river valley
                    e = 0.5 * d + 0.12 * _hash(r, c, seed + 1)
                    if r in BRIDGES:                      # raised bridge
                        e = BRIDGES[r]
                else:                                     # banks, higher ground
                    e = 4.5 + 0.3 * (d - 4) + 0.12 * _hash(r, c, seed + 1)
                    if not road and _hash(r, c, seed) < 0.8:
                        self.building[r][c] = True        # building = wall
                self.elev[r][c] = e

    def cost_grid(self, level):
        """Return grid of travel costs for a water level. None = blocked."""
        grid = [[None] * COLS for _ in range(ROWS)]
        for r in range(ROWS):
            for c in range(COLS):
                if self.building[r][c]:
                    continue
                depth = level - self.elev[r][c]
                if depth >= BLOCK_DEPTH:
                    continue                              # too deep
                grid[r][c] = 1.0 + 4.0 * depth if depth > 0 else 1.0
        return grid

    def depth(self, r, c, level):
        return max(0.0, level - self.elev[r][c])


# ----------------------------------------------------------------------------
# 2. HELPERS
# ----------------------------------------------------------------------------
def neighbors(grid, node):
    """4-directional neighbours that are inside the map and not blocked."""
    r, c = node
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        nr, nc = r + dr, c + dc
        if 0 <= nr < ROWS and 0 <= nc < COLS and grid[nr][nc] is not None:
            yield (nr, nc), grid[nr][nc]


def heuristic(a, b):
    """Manhattan distance. Admissible because every step costs at least 1."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def rebuild(came_from, goal):
    if goal not in came_from:
        return None
    path, node = [], goal
    while node is not None:
        path.append(node)
        node = came_from[node]
    return path[::-1]


def path_cost(grid, path):
    return sum(grid[r][c] for r, c in path[1:]) if path else None


# ----------------------------------------------------------------------------
# 3. THE FIVE ALGORITHMS
# ----------------------------------------------------------------------------
def bfs(grid, start, goal):
    """Queue. Fewest steps, ignores flood cost."""
    came, order = {start: None}, []
    q = deque([start])
    while q:
        node = q.popleft()
        order.append(node)
        if node == goal:
            break
        for nb, _ in neighbors(grid, node):
            if nb not in came:
                came[nb] = node
                q.append(nb)
    return came, order


def dfs(grid, start, goal):
    """Stack. Goes deep first, finds *a* route, usually a bad one."""
    came, order, seen = {start: None}, [], set()
    stack = [start]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        order.append(node)
        if node == goal:
            break
        for nb, _ in neighbors(grid, node):
            if nb not in seen:
                if nb not in came or nb not in seen:
                    came[nb] = node
                stack.append(nb)
    return came, order


def ucs(grid, start, goal):
    """Priority queue ordered by cost so far. Cheapest (safest) route."""
    came, cost, order = {start: None}, {start: 0.0}, []
    pq, n = [(0.0, 0, start)], 0
    done = set()
    while pq:
        g, _, node = heapq.heappop(pq)
        if node in done:
            continue
        done.add(node)
        order.append(node)
        if node == goal:
            break
        for nb, step in neighbors(grid, node):
            ng = g + step
            if nb not in cost or ng < cost[nb]:
                cost[nb] = ng
                came[nb] = node
                n += 1
                heapq.heappush(pq, (ng, n, nb))
    return came, order


def greedy(grid, start, goal):
    """Priority queue ordered by heuristic only. Fast, not optimal."""
    came, order = {start: None}, []
    pq, n = [(heuristic(start, goal), 0, start)], 0
    while pq:
        _, _, node = heapq.heappop(pq)
        order.append(node)
        if node == goal:
            break
        for nb, _ in neighbors(grid, node):
            if nb not in came:
                came[nb] = node
                n += 1
                heapq.heappush(pq, (heuristic(nb, goal), n, nb))
    return came, order


def astar(grid, start, goal):
    """Priority queue ordered by cost so far + heuristic. Optimal and focused."""
    came, cost, order = {start: None}, {start: 0.0}, []
    pq, n = [(heuristic(start, goal), 0, start)], 0
    done = set()
    while pq:
        _, _, node = heapq.heappop(pq)
        if node in done:
            continue
        done.add(node)
        order.append(node)
        if node == goal:
            break
        for nb, step in neighbors(grid, node):
            ng = cost[node] + step
            if nb not in cost or ng < cost[nb]:
                cost[nb] = ng
                came[nb] = node
                n += 1
                heapq.heappush(pq, (ng + heuristic(nb, goal), n, nb))
    return came, order


ALGORITHMS = {"BFS": bfs, "DFS": dfs, "UCS": ucs, "Greedy": greedy, "A*": astar}


def plan(grid, algo, start=START, goal=GOAL):
    """Run one algorithm; return path, cost, nodes explored, time (ms), order."""
    t0 = time.perf_counter()
    came, order = ALGORITHMS[algo](grid, start, goal)
    ms = (time.perf_counter() - t0) * 1000
    path = rebuild(came, goal)
    return {
        "algo": algo,
        "path": path,
        "cost": path_cost(grid, path),
        "steps": len(path) - 1 if path else None,
        "explored": len(order),
        "ms": ms,
        "order": order,
    }


# ----------------------------------------------------------------------------
# 4. COMPARISON TABLE (great for the report)
# ----------------------------------------------------------------------------
def crossing_row(path):
    """Which row does the route use to cross the river column?"""
    if not path:
        return "-"
    for r, c in path:
        if c == RIVER_COL:
            return str(r)
    return "-"


def comparison(town, levels=(0.5, 1.5, 3.0, 4.5, 5.5)):
    for level in levels:
        grid = town.cost_grid(level)
        print(f"\nWater level {level:.2f}")
        print(f"{'Algorithm':<9}{'Steps':>7}{'Cost':>9}{'Explored':>10}{'Time ms':>9}{'Bridge row':>12}")
        print("-" * 56)
        for name in ALGORITHMS:
            res = plan(grid, name)
            if res["path"] is None:
                print(f"{name:<9}{'no safe route':>47}")
            else:
                print(f"{name:<9}{res['steps']:>7}{res['cost']:>9.1f}{res['explored']:>10}"
                      f"{res['ms']:>9.2f}{crossing_row(res['path']):>12}")


# ----------------------------------------------------------------------------
# 5. LIVE PYGAME DEMO
# ----------------------------------------------------------------------------
def run_demo():
    try:
        import pygame
    except ImportError:
        sys.exit("Install pygame first:  pip install pygame")

    CELL, PANEL = 28, 110
    W, H = COLS * CELL, ROWS * CELL + PANEL
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("AI Flood Escape and Safe Route Planner")
    font = pygame.font.SysFont("arial", 16)
    big = pygame.font.SysFont("arial", 20, bold=True)
    clock = pygame.time.Clock()

    town = Town()
    names = list(ALGORITHMS)
    algo, level, playing, show_explored = "A*", LEVEL_MIN, False, True
    last_tick = 0
    result = None
    dirty = True

    def water_color(depth):
        t = min(depth / BLOCK_DEPTH, 1.0)
        return (int(170 - 130 * t), int(210 - 120 * t), int(245 - 85 * t))

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    return
                if e.key == pygame.K_SPACE:
                    playing = not playing
                elif e.key == pygame.K_RIGHT:
                    level, dirty = min(LEVEL_MAX, level + LEVEL_STEP), True
                elif e.key == pygame.K_LEFT:
                    level, dirty = max(LEVEL_MIN, level - LEVEL_STEP), True
                elif e.key == pygame.K_r:
                    level, playing, dirty = LEVEL_MIN, False, True
                elif e.key == pygame.K_e:
                    show_explored = not show_explored
                elif pygame.K_1 <= e.key <= pygame.K_5:
                    algo, dirty = names[e.key - pygame.K_1], True

        now = pygame.time.get_ticks()
        if playing and now - last_tick > 700:          # water rises every 0.7 s
            last_tick = now
            if level < LEVEL_MAX:
                level, dirty = min(LEVEL_MAX, level + LEVEL_STEP), True
            else:
                playing = False

        if dirty:                                       # re-plan whenever things change
            grid = town.cost_grid(level)
            result = plan(grid, algo)
            dirty = False

        screen.fill((245, 245, 245))
        explored = set(result["order"]) if show_explored else set()
        for r in range(ROWS):
            for c in range(COLS):
                rect = pygame.Rect(c * CELL, r * CELL, CELL - 1, CELL - 1)
                depth = town.depth(r, c, level)
                if town.building[r][c]:
                    col = (90, 90, 96)
                elif depth >= BLOCK_DEPTH:
                    col = (20, 40, 110)
                elif depth > 0:
                    col = water_color(depth)
                else:
                    col = (225, 215, 190)
                if (r, c) in explored and not town.building[r][c] and depth < BLOCK_DEPTH:
                    col = tuple(int(v * 0.8 + 255 * 0.2 * (i == 1)) for i, v in enumerate(col))
                pygame.draw.rect(screen, col, rect)
        if result["path"]:
            pts = [(c * CELL + CELL // 2, r * CELL + CELL // 2) for r, c in result["path"]]
            pygame.draw.lines(screen, (220, 40, 40), False, pts, 5)
        for (r, c), col in ((START, (40, 170, 70)), (GOAL, (240, 190, 30))):
            pygame.draw.circle(screen, col, (c * CELL + CELL // 2, r * CELL + CELL // 2), CELL // 2 - 2)
            pygame.draw.circle(screen, (0, 0, 0), (c * CELL + CELL // 2, r * CELL + CELL // 2), CELL // 2 - 2, 2)

        y = ROWS * CELL + 8
        screen.blit(big.render(f"Algorithm: {algo}    Water level: {level:.2f}", True, (20, 20, 20)), (10, y))
        if result["path"]:
            info = (f"Route found: {result['steps']} steps, cost {result['cost']:.1f}, "
                    f"{result['explored']} cells explored, {result['ms']:.2f} ms, bridge row {crossing_row(result['path'])}")
            screen.blit(font.render(info, True, (20, 100, 20)), (10, y + 30))
        else:
            screen.blit(font.render("NO SAFE ROUTE: water has cut every road", True, (190, 20, 20)), (10, y + 30))
        help_txt = "SPACE play/pause flood | LEFT/RIGHT water level | 1 BFS 2 DFS 3 UCS 4 Greedy 5 A* | E explored | R reset"
        screen.blit(font.render(help_txt, True, (70, 70, 70)), (10, y + 58))
        pygame.display.flip()
        clock.tick(30)


if __name__ == "__main__":
    if "--demo" in sys.argv:
        run_demo()
    else:
        comparison(Town())
