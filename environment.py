"""2D grid environment: buildings, hazards, rubble, chargers and a safe zone."""
from __future__ import annotations
from collections import deque

FLOOR, WALL, HAZARD, ROUGH, SAFE, CHARGER = range(6)
TERRAIN_NAMES = {FLOOR: "road", WALL: "building", HAZARD: "hazard",
                 ROUGH: "rubble", SAFE: "safe zone", CHARGER: "charger"}
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Environment:
    """Grid world. Coordinates are (x, y); ``grid[y][x]`` holds a terrain id."""

    MAX_HAZARD_CELLS = 45

    def __init__(self, cfg, rng):
        if cfg.width < 20 or cfg.height < 20:
            raise ValueError("grid must be at least 20 x 20")
        self.cfg, self.rng = cfg, rng
        self.w, self.h = cfg.width, cfg.height
        self.version = 0                      # bumped whenever terrain changes
        self.john_start = (2, self.h - 3)
        self.t800_start = (3, self.h - 3)
        self.safe_cells = [(x, y) for x in range(self.w - 5, self.w - 2)
                           for y in range(2, 5)]
        self.reserved = set(self.safe_cells) | {
            (x, y) for x in range(0, 7) for y in range(self.h - 6, self.h)}
        self.chargers: list[tuple[int, int]] = []
        self.grid: list[list[int]] = []
        self.t1000_start = None
        self._generate()
        self.open_cells = sorted((x, y) for y in range(self.h)
                                 for x in range(self.w) if self.grid[y][x] != WALL)

    # ---------------------------------------------------------- generation
    def _generate(self):
        for _ in range(200):
            self.grid = [[FLOOR] * self.w for _ in range(self.h)]
            self._place_buildings()
            self._place_blobs(HAZARD, self.cfg.hazard_blobs, 3, 6)
            self._place_blobs(ROUGH, self.cfg.rough_blobs, 5, 10)
            self._place_chargers()
            for x, y in self.safe_cells:
                self.grid[y][x] = SAFE
            reach = self._reachable(self.john_start)
            if (self.safe_cells[0] in reach and self.t800_start in reach
                    and all(c in reach for c in self.chargers)):
                cands = sorted(c for c in reach
                               if abs(c[0] - self.john_start[0]) +
                               abs(c[1] - self.john_start[1]) >= 14
                               and self.grid[c[1]][c[0]] in (FLOOR, ROUGH)
                               and c not in self.reserved)
                if cands:
                    self.t1000_start = self.rng.choice(cands)
                    return
        raise RuntimeError("could not generate a connected map")

    def _place_buildings(self):
        target = int(self.w * self.h * self.cfg.wall_density)
        placed = tries = 0
        while placed < target and tries < 2000:
            tries += 1
            bw, bh = self.rng.randint(2, 5), self.rng.randint(2, 4)
            x = self.rng.randint(0, self.w - bw)
            y = self.rng.randint(0, self.h - bh)
            cells = [(x + i, y + j) for i in range(bw) for j in range(bh)]
            if any(c in self.reserved or self.grid[c[1]][c[0]] != FLOOR for c in cells):
                continue
            for cx, cy in cells:
                self.grid[cy][cx] = WALL
            placed += len(cells)

    def _place_blobs(self, kind, count, lo, hi):
        for _ in range(count):
            for _try in range(50):
                x, y = self.rng.randint(0, self.w - 1), self.rng.randint(0, self.h - 1)
                if (x, y) in self.reserved or self.grid[y][x] != FLOOR:
                    continue
                cells, size = [(x, y)], self.rng.randint(lo, hi)
                self.grid[y][x] = kind
                guard = 0
                while len(cells) < size and guard < size * 10:
                    guard += 1
                    cx, cy = self.rng.choice(cells)
                    dx, dy = self.rng.choice(DIRS)
                    n = (cx + dx, cy + dy)
                    if (self.in_bounds(n) and n not in self.reserved
                            and self.grid[n[1]][n[0]] == FLOOR):
                        self.grid[n[1]][n[0]] = kind
                        cells.append(n)
                break

    def _place_chargers(self):
        self.chargers, tries = [], 0
        while len(self.chargers) < self.cfg.chargers and tries < 500:
            tries += 1
            x, y = self.rng.randint(0, self.w - 1), self.rng.randint(0, self.h - 1)
            if ((x, y) in self.reserved or self.grid[y][x] != FLOOR
                    or abs(x - self.john_start[0]) + abs(y - self.john_start[1]) < 8):
                continue
            self.grid[y][x] = CHARGER
            self.chargers.append((x, y))

    def _reachable(self, start):
        seen, q = {start}, deque([start])
        while q:
            cur = q.popleft()
            for n in self.neighbors(cur):
                if n not in seen:
                    seen.add(n)
                    q.append(n)
        return seen

    # ------------------------------------------------------------- queries
    def in_bounds(self, p):
        return 0 <= p[0] < self.w and 0 <= p[1] < self.h

    def terrain(self, p):
        return self.grid[p[1]][p[0]]

    def passable(self, p):
        """Boundary handling: anything outside the grid or a building is blocked."""
        return self.in_bounds(p) and self.grid[p[1]][p[0]] != WALL

    def neighbors(self, p):
        for dx, dy in DIRS:
            q = (p[0] + dx, p[1] + dy)
            if self.passable(q):
                yield q

    def move_points(self, p, kind):
        """Movement points needed to enter a cell (rubble slows everyone but T-1000)."""
        return 2 if self.terrain(p) == ROUGH and kind != "T-1000" else 1

    def plan_cost(self, p, kind):
        """Cost used by path planners (adds a hazard penalty)."""
        c = self.move_points(p, kind)
        if self.terrain(p) == HAZARD:
            c += 2 if kind == "T-1000" else 6
        return c

    def line_of_sight(self, a, b):
        """Bresenham line; buildings block vision."""
        x0, y0 = a
        x1, y1 = b
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx - dy
        while (x0, y0) != (x1, y1):
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy
            if (x0, y0) != (x1, y1) and self.grid[y0][x0] == WALL:
                return False
        return True

    # ------------------------------------------------------------ dynamics
    def update(self, step):
        """Changing conditions: hazards slowly spread, forcing re-planning."""
        new = []
        iv = self.cfg.hazard_spread_interval
        if iv and step % iv == 0:
            cell = self._spread_hazard()
            if cell:
                new.append(cell)
        return new

    def _spread_hazard(self):
        hz = [(x, y) for y in range(self.h) for x in range(self.w)
              if self.grid[y][x] == HAZARD]
        if not hz or len(hz) >= self.MAX_HAZARD_CELLS:
            return None
        for _ in range(10):
            cx, cy = self.rng.choice(hz)
            dx, dy = self.rng.choice(DIRS)
            n = (cx + dx, cy + dy)
            if self.in_bounds(n) and self.grid[n[1]][n[0]] in (FLOOR, ROUGH):
                self.grid[n[1]][n[0]] = HAZARD
                self.version += 1
                return n
        return None
