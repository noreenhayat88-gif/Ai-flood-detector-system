
import heapq
import sys
import time
from collections import deque

ROWS, COLS = 21, 29
START = (6, 0)
GOAL = (12, 28)
RIVER_COL = 14
BRIDGES = {4: 3.0, 16: 4.0}
BLOCK_DEPTH = 2.0
LEVEL_MIN, LEVEL_MAX, LEVEL_STEP = 0.5, 5.75, 0.25
SEED = 7

def _hash(r, c, salt):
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

                if d <= 4:
                    e = 0.5 * d + 0.12 * _hash(r, c, seed + 1)
                    if r in BRIDGES:
                        e = BRIDGES[r]

                else:
                    e = 4.5 + 0.3 * (d - 4) + 0.12 * _hash(r, c, seed + 1)
                    if not road and _hash(r, c, seed) < 0.8:
                        self.building[r][c] = True

                self.elev[r][c] = e

    def cost_grid(self, level):
        grid = [[None] * COLS for _ in range(ROWS)]

        for r in range(ROWS):
            for c in range(COLS):
                if self.building[r][c]:
                    continue

                depth = level - self.elev[r][c]

                if depth >= BLOCK_DEPTH:
                    continue

                grid[r][c] = 1.0 + 4.0 * depth if depth > 0 else 1.0

        return grid

    def depth(self, r, c, level):
        return max(0.0, level - self.elev[r][c])

def neighbors(grid, node):
    rows = len(grid)
    cols = len(grid[0])

    r, c = node

    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        nr, nc = r + dr, c + dc

        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] is not None:
            yield (nr, nc), grid[nr][nc]

def heuristic(a,b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])

def rebuild(came_from,goal):
        if goal not in came_from:
            return None
        path, node = [],goal
        while node is not None:
            path.append(node)
            node = came_from[node]
        return path[::-1]

def path_cost(grid,path):
        return sum(grid[r][c] for r,c in path[1:]) if path else None

def bfs(grid,start,goal):
        came, order = {start : None}, []
        q = deque([start])
        while q:
            node = q.popleft()
            order.append(node)
            if node == goal:
                break
            for nb, _ in neighbors(grid,node):
                if nb not in came:
                    came[nb] = node
                    q.append(nb)
        return came, order

def dfs(grid,start,goal):
        came, order, seen = {start: None}, [], set ()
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
                if nb not in seen and nb not in came:
                    came[nb] = node
                    stack.append(nb)
        return came, order
                    