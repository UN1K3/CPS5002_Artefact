"""Path planning written from scratch (no external algorithm libraries)."""
import heapq
from itertools import count

INF = float("inf")


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar(env, start, goal, kind, extra=None, blocked=frozenset()):
    """A* over the 4-connected grid.

    Returns the list of cells from the one after ``start`` up to ``goal``,
    ``[]`` if already there, or ``None`` if no route exists.
    ``extra`` maps cell -> additional cost, ``blocked`` is a set of cells
    (e.g. other agents) that may not be entered (the goal is always allowed).
    """
    if start == goal:
        return []
    if not env.passable(goal):
        return None
    tie = count()
    open_heap = [(manhattan(start, goal), 0, next(tie), start)]
    g = {start: 0}
    came = {}
    while open_heap:
        _, gc, _, cur = heapq.heappop(open_heap)
        if cur == goal:
            path = []
            while cur != start:
                path.append(cur)
                cur = came[cur]
            return path[::-1]
        if gc > g.get(cur, INF):
            continue
        for nb in env.neighbors(cur):
            if nb in blocked and nb != goal:
                continue
            ng = gc + env.plan_cost(nb, kind) + (extra.get(nb, 0) if extra else 0)
            if ng < g.get(nb, INF):
                g[nb] = ng
                came[nb] = cur
                heapq.heappush(open_heap, (ng + manhattan(nb, goal), ng, next(tie), nb))
    return None


def dist_field(env, sources, kind, uniform=False):
    """Dijkstra distance map from one or more source cells (2D list, INF = unreachable)."""
    field = [[INF] * env.w for _ in range(env.h)]
    heap = []
    for s in sources:
        field[s[1]][s[0]] = 0
        heap.append((0, s))
    heapq.heapify(heap)
    while heap:
        d, cur = heapq.heappop(heap)
        if d > field[cur[1]][cur[0]]:
            continue
        for nb in env.neighbors(cur):
            nd = d + (1 if uniform else env.plan_cost(nb, kind))
            if nd < field[nb[1]][nb[0]]:
                field[nb[1]][nb[0]] = nd
                heapq.heappush(heap, (nd, nb))
    return field


def greedy_step(env, pos, goal, occupied):
    """Naive baseline: step to the neighbour with the smallest Manhattan distance.

    Has no memory and no look-ahead, so it can oscillate in front of walls.
    """
    best, best_d = None, INF
    for nb in env.neighbors(pos):
        if nb in occupied:
            continue
        d = manhattan(nb, goal)
        if d < best_d:
            best, best_d = nb, d
    return best
