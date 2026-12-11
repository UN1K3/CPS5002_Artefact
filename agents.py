"""Autonomous agents: John Connor, the T-800 guardian and the T-1000 adversary.

Every agent follows the same loop each tick:
    perceive -> update internal state -> decide -> act
``decide`` returns (state, utility_scores) so that the reasoning can be logged.
"""
from __future__ import annotations
from collections import deque

from config import JOHN_P, T800_P, T1000_P
from environment import FLOOR, HAZARD, ROUGH, CHARGER
from pathfinding import astar, dist_field, greedy_step, manhattan, INF


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def finite(v, cap=200):
    return v if v < INF else cap


def clip01(v):
    return max(0.0, min(1.0, v))


class Agent:
    kind = "Agent"

    def __init__(self, name, pos, cfg, hp, vision):
        self.name, self.pos, self.cfg = name, pos, cfg
        self.max_health = self.health = hp
        self.vision = vision
        self.alive = True
        self.state = "IDLE"
        self.points = 0.0                 # accumulated movement points
        self.memory: dict[str, tuple] = {}  # name -> (last seen pos, step)
        self.visible: set[str] = set()
        self.stunned = 0
        self.path_hist = [pos]
        self.distance = 0
        self.blocked_steps = 0
        self.damage_dealt = 0.0
        self.damage_taken = 0.0
        self.hazard_damage = 0.0

    # --------------------------------------------------------- template
    def speed(self):
        return 1.0

    def update_internal(self, sim):
        pass

    def on_move(self, need):
        pass

    def decide(self, sim):          # pragma: no cover - overridden
        raise NotImplementedError

    def act(self, sim, state):      # pragma: no cover - overridden
        raise NotImplementedError

    def step(self, sim):
        if not self.alive:
            return
        self.points = min(self.points + self.speed(), 2.0)
        self.perceive(sim)
        sim.share_knowledge(self)
        self.update_internal(sim)
        if self.stunned > 0:
            self.stunned -= 1
            self.state = "STUNNED"
            sim.log_decision(self, {"STUNNED": 1.0})
            return
        state, scores = self.decide(sim)
        self.state = state
        sim.log_decision(self, scores)
        self.act(sim, state)

    # ------------------------------------------------------- perception
    def perceive(self, sim):
        self.visible = set()
        for o in sim.agents:
            if o is self or not o.alive:
                continue
            if cheb(self.pos, o.pos) <= self.vision and sim.env.line_of_sight(self.pos, o.pos):
                self.visible.add(o.name)
                self.memory[o.name] = (o.pos, sim.step_no)
        self._sim_step = sim.step_no

    def known(self, name, max_age):
        """Last known position of ``name`` if seen within ``max_age`` steps."""
        m = self.memory.get(name)
        if m and self._sim_step - m[1] <= max_age:
            return m[0]
        return None

    def age(self, name):
        m = self.memory.get(name)
        return self._sim_step - m[1] if m else 10 ** 6

    # ----------------------------------------------------------- action
    def next_step(self, sim, goal, extra=None):
        """Next cell on the way to ``goal`` using the configured navigation."""
        if goal is None or goal == self.pos:
            return None
        occ = sim.occupied_cells(exclude=self)
        if self.cfg.nav == "greedy":
            return greedy_step(sim.env, self.pos, goal, occ)
        path = astar(sim.env, self.pos, goal, self.kind, extra=extra, blocked=occ)
        if path is None:                      # corridor blocked by an agent
            path = astar(sim.env, self.pos, goal, self.kind, extra=extra)
        return path[0] if path else None

    def try_move(self, sim, cell):
        if cell is None or cell == self.pos:
            return False
        if cell in sim.occupied_cells(exclude=self):
            self.blocked_steps += 1
            return False
        need = sim.env.move_points(cell, self.kind)
        if self.points + 1e-9 < need:
            return False
        self.points -= need
        self.pos = cell
        self.distance += 1
        self.path_hist.append(cell)
        self.on_move(need)
        return True

    def attack(self, sim, target, dmg, hit_prob):
        hit = sim.rng.random() < hit_prob
        sim.log_event(f"{self.name} attacks {target.name}: "
                      f"{'HIT -' + str(dmg) if hit else 'MISS'}")
        if hit:
            target.take_damage(dmg)
            self.damage_dealt += dmg
        return hit

    def take_damage(self, amount):
        self.health -= amount
        self.damage_taken += amount
        if self.health <= 0:
            self.health, self.alive = 0, False

    def revisit_ratio(self):
        n = len(self.path_hist)
        return 1 - len(set(self.path_hist)) / n if n else 0.0


# =====================================================================
class John(Agent):
    """Primary target. basic = walk to safety; utility = state chosen by scores."""
    kind = "John"

    def __init__(self, name, pos, cfg):
        super().__init__(name, pos, cfg, JOHN_P["hp"], JOHN_P["vision"])
        self.stamina = JOHN_P["stamina"]

    def speed(self):
        return 1.0 if self.stamina > 0 else 0.5

    def threat_info(self, sim):
        tpos = self.known("T-1000", 8)
        if tpos is None:
            return None, 0.0
        age, d = self.age("T-1000"), cheb(self.pos, tpos)
        if age == 0:
            lvl = max(0.15, 1 - (d - 1) / (self.vision + 2))
        else:
            lvl = 0.6 * (1 - age / 9)
        return tpos, clip01(lvl)

    def decide(self, sim):
        if self.cfg.john_mode == "basic":
            return "TRAVEL", {"TRAVEL": 1.0}
        tpos, lvl = self.threat_info(sim)
        guardian = self.known("T-800", 10)
        stam = self.stamina / JOHN_P["stamina"]
        scores = {"TRAVEL": 0.6,
                  "EVADE": lvl if tpos else 0.0,
                  "SEEK_GUARDIAN": 0.0,
                  "REST": ((1 - stam) ** 2) * 1.2 * (1 - lvl)}
        # hide behind the T-800 only while it is still closer than the threat and
        # John has not yet reached it; once covered, John keeps moving to safety
        if (tpos and guardian and cheb(self.pos, guardian) > 1
                and cheb(self.pos, guardian) <= cheb(self.pos, tpos)):
            scores["SEEK_GUARDIAN"] = 1.1 * lvl
        state = max(scores, key=scores.get)
        return state, {k: round(v, 3) for k, v in scores.items()}

    def act(self, sim, state):
        if state == "REST":
            self.stamina = min(JOHN_P["stamina"], self.stamina + JOHN_P["rest_gain"])
            return
        if state == "TRAVEL":
            nxt = self._toward_safety(sim)
        elif state == "EVADE":
            nxt = self._flee_step(sim)
        else:
            nxt = self._guardian_step(sim)
        if self.try_move(sim, nxt):
            self.stamina = max(0.0, self.stamina - (
                JOHN_P["sprint_cost"] if state == "EVADE" else JOHN_P["walk_cost"]))
        else:
            self.stamina = min(JOHN_P["stamina"], self.stamina + 1)

    # -------------------------------------------------------- helpers
    def _toward_safety(self, sim):
        if self.cfg.nav == "greedy":
            goal = min(sim.env.safe_cells, key=lambda c: manhattan(self.pos, c))
            return greedy_step(sim.env, self.pos, goal, sim.occupied_cells(exclude=self))
        gf, occ = sim.goal_field(), sim.occupied_cells(exclude=self)
        cands = [n for n in sim.env.neighbors(self.pos) if n not in occ]
        if not cands:
            return None
        return min(cands, key=lambda n: gf[n[1]][n[0]])

    def _flee_step(self, sim):
        tpos, _ = self.threat_info(sim)
        tf = dist_field(sim.env, [tpos], "T-1000", uniform=True)
        gf, occ = sim.goal_field(), sim.occupied_cells(exclude=self)

        def score(c):
            s = finite(tf[c[1]][c[0]]) - 0.35 * finite(gf[c[1]][c[0]])
            if sim.env.terrain(c) == HAZARD:
                s -= 8
            return s
        cands = [self.pos] + [n for n in sim.env.neighbors(self.pos) if n not in occ]
        best = max(cands, key=score)
        return None if best == self.pos else best

    def _guardian_step(self, sim):
        gpos, (tpos, _) = self.known("T-800", 10), self.threat_info(sim)
        tf = dist_field(sim.env, [tpos], "T-1000", uniform=True)
        spots = [gpos] + list(sim.env.neighbors(gpos))
        occ = sim.occupied_cells(exclude=self)
        spots = [s for s in spots if s == self.pos or s not in occ]
        # stand where the T-800 is between John and the threat
        target = max(spots, key=lambda s: (finite(tf[s[1]][s[0]]), -manhattan(s, self.pos)))
        if target == gpos:
            target = min([s for s in spots if s != gpos] or [gpos],
                         key=lambda s: manhattan(s, self.pos))
        return None if target == self.pos else self.next_step(sim, target)


# =====================================================================
class T800(Agent):
    """Guardian. Modes: follow (baseline), fsm (rules), utility (scored states)."""
    kind = "T-800"

    def __init__(self, name, pos, cfg):
        super().__init__(name, pos, cfg, T800_P["hp"], T800_P["vision"])
        self.energy = T800_P["start_energy"]

    def speed(self):
        return 1.0 if self.energy > 0 else 0.4

    def update_internal(self, sim):
        self.energy = max(0.0, self.energy - T800_P["idle_cost"])
        if sim.env.terrain(self.pos) == CHARGER:
            self.energy = min(T800_P["max_energy"], self.energy + T800_P["charge_rate"])

    def on_move(self, need):
        self.energy = max(0.0, self.energy - T800_P["move_cost"] * need)

    def threat_info(self, sim):
        tpos = self.known("T-1000", 12)
        if tpos is None:
            return None, 0, 0.0
        age, d = self.age("T-1000"), cheb(tpos, sim.john.pos)
        lvl = clip01(1 - (d - 1) / 14) * max(0.0, 1 - age / 12)
        return tpos, age, lvl

    def decide(self, sim):
        t = sim.t1000
        tpos, age, lvl = self.threat_info(sim)
        seen = t.alive and "T-1000" in self.visible
        can_hit = self.energy >= T800_P["attack_cost"]
        adjacent = seen and cheb(self.pos, t.pos) <= 1 and can_hit
        mode = self.cfg.t800_mode
        if mode == "follow":
            st = "ATTACK" if adjacent else "ESCORT"
            return st, {st: 1.0}
        if mode == "fsm":
            if adjacent:
                st = "ATTACK"
            elif seen and cheb(self.pos, t.pos) <= 6:
                st = "PURSUE"
            else:
                st = "ESCORT"
            return st, {st: 1.0}
        # ---- utility-based decision making ----
        ef = self.energy / T800_P["max_energy"]
        scores = {"ESCORT": 0.4 + (0.3 if cheb(self.pos, sim.john.pos) > 3 else 0.0),
                  "ATTACK": 2.0 if adjacent else 0.0,
                  "INTERCEPT": 0.0, "PURSUE": 0.0, "RECHARGE": 0.0}
        if tpos:
            key = "INTERCEPT" if self.cfg.t800_intercept else "PURSUE"
            scores[key] = 1.2 * lvl
            if seen:
                scores["PURSUE"] = max(scores["PURSUE"],
                                       0.5 * self.health / self.max_health)
        if self.cfg.t800_energy_aware and ef < 0.4:
            need = ((0.4 - ef) / 0.4) * 1.1 + 0.3
            scores["RECHARGE"] = need * (0.4 if lvl > 0.7 else 1.0)
        state = max(scores, key=scores.get)
        return state, {k: round(v, 3) for k, v in scores.items()}

    def act(self, sim, state):
        t = sim.t1000
        if state == "ATTACK":
            self.energy = max(0.0, self.energy - T800_P["attack_cost"])
            hit = self.attack(sim, t, T800_P["dmg"], T800_P["hit"])
            if hit and sim.rng.random() < T800_P["stun_chance"] and t.alive:
                t.stunned = T800_P["stun_steps"]
                sim.log_event("T-1000 is stunned by the T-800")
            return
        goal = None
        if state == "ESCORT":
            goal = None if cheb(self.pos, sim.john.pos) <= 2 else sim.john.pos
        elif state == "PURSUE":
            goal = self.known("T-1000", 12)
        elif state == "INTERCEPT":
            goal = self._intercept_cell(sim)
        elif state == "RECHARGE":
            goal = self._nearest_charger(sim)
        self.try_move(sim, self.next_step(sim, goal))

    def _intercept_cell(self, sim):
        """Pick the cell on the T-1000's predicted route closest to John that the
        T-800 can reach no later than the T-1000 (a blocking position)."""
        tpos, john = self.known("T-1000", 12), sim.john.pos
        route = astar(sim.env, tpos, john, "T-1000")
        if not route:
            return john
        d8 = dist_field(sim.env, [self.pos], "T-800")
        cells = route[:-1] or route
        best, best_gap = None, INF
        for i in range(len(cells) - 1, -1, -1):
            gap = finite(d8[cells[i][1]][cells[i][0]]) - (i + 1)
            if gap <= 0:
                return cells[i]
            if gap < best_gap:
                best, best_gap = cells[i], gap
        return best

    def _nearest_charger(self, sim):
        if sim.env.terrain(self.pos) == CHARGER:
            return None
        d8 = dist_field(sim.env, [self.pos], "T-800")
        return min(sim.env.chargers, key=lambda c: finite(d8[c[1]][c[0]]))


# =====================================================================
class T1000(Agent):
    """Adversary. Modes: chase (omniscient baseline), fsm, adaptive (utility)."""
    kind = "T-1000"

    def __init__(self, name, pos, cfg, env):
        super().__init__(name, pos, cfg, T1000_P["hp"], T1000_P["vision"])
        self.env = env
        self.seen = [[-999] * env.w for _ in range(env.h)]
        self.search_target = None
        self.checked_last = False
        self.ambush_timer = 0
        self.retreating = False
        self.progress = deque(maxlen=6)
        self.strategy_switches = 0
        self.ambush_cell = self._pick_ambush_cell(env)

    def speed(self):
        return 1.0 if self.health >= 25 else 0.7     # damage reduces mobility

    @staticmethod
    def _pick_ambush_cell(env):
        ring = [c for c in env.open_cells
                if min(manhattan(c, s) for s in env.safe_cells) == 2
                and env.terrain(c) in (FLOOR, ROUGH)]
        return ring[len(ring) // 2] if ring else env.safe_cells[0]

    def update_internal(self, sim):
        x0, y0 = self.pos
        for y in range(max(0, y0 - 4), min(self.env.h, y0 + 5)):
            row = self.seen[y]
            for x in range(max(0, x0 - 4), min(self.env.w, x0 + 5)):
                row[x] = sim.step_no
        if self.health < self.max_health:
            self.health = min(self.max_health, self.health + T1000_P["regen"])
        if "John" in self.visible:
            self.checked_last = False
            self.ambush_timer = 0

    # ------------------------------------------------------------ decide
    def decide(self, sim):
        mode, john = self.cfg.t1000_mode, sim.john
        jvis = "John" in self.visible
        adjacent = jvis and cheb(self.pos, john.pos) <= 1
        jpos, age = self.known("John", 10 ** 6), self.age("John")
        if mode == "chase":
            st = "ATTACK" if cheb(self.pos, john.pos) <= 1 else "PURSUE"
            return st, {st: 1.0}
        if mode == "fsm":
            st = "ATTACK" if adjacent else ("PURSUE" if jpos and age <= 6 else "SEARCH")
            return st, {st: 1.0}
        # ---- adaptive, utility-based ----
        hf = self.health / self.max_health
        t800_near = ("T-800" in self.visible and
                     cheb(self.pos, sim.t800.pos) <= 7)
        scores = {"SEARCH": 0.4, "PURSUE": 0.0, "AMBUSH": 0.0,
                  "ATTACK": 2.0 if adjacent else 0.0, "RETREAT": 0.0}
        if jpos and age <= 5:
            scores["PURSUE"] = 1.0
        elif self.ambush_timer < T1000_P["ambush_limit"]:
            scores["AMBUSH"] = 0.6
        if self.retreating and hf < 0.6 and t800_near:
            scores["RETREAT"] = 1.5
        elif hf < 0.4 and t800_near:
            scores["RETREAT"] = 0.9 + (0.4 - hf) * 2
        self.retreating = scores["RETREAT"] > 0
        state = max(scores, key=scores.get)
        return state, {k: round(v, 3) for k, v in scores.items()}

    # --------------------------------------------------------------- act
    def act(self, sim, state):
        john = sim.john
        if state == "ATTACK":
            self.attack(sim, john, T1000_P["dmg_john"], T1000_P["hit"])
            return
        goal, extra = None, None
        if state == "PURSUE":
            goal = john.pos if self.cfg.t1000_mode == "chase" else self.known("John", 10 ** 6)
            if self.cfg.t1000_mode == "adaptive":
                extra = self._flank_costs(sim, goal)
        elif state == "SEARCH":
            goal = self._search_goal(sim)
        elif state == "AMBUSH":
            if self.pos == self.ambush_cell:
                self.ambush_timer += 1
            else:
                goal = self.ambush_cell
                self.ambush_timer += 0.5
            if self.ambush_timer >= T1000_P["ambush_limit"]:
                self.strategy_switches += 1
                sim.log_event("T-1000 abandons ambush strategy and switches to search")
        elif state == "RETREAT":
            self.health = min(self.max_health, self.health + T1000_P["retreat_regen"])
            goal = self._retreat_goal(sim)
        self.try_move(sim, self.next_step(sim, goal, extra))

    # ------------------------------------------------------- behaviours
    def _flank_costs(self, sim, goal):
        """Penalise cells around the T-800 and recently-failed routes (flanking)."""
        extra = {}
        if "T-800" in self.visible and cheb(self.pos, sim.t800.pos) <= 8:
            tx, ty = sim.t800.pos
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    extra[(tx + dx, ty + dy)] = 6
        dist = manhattan(self.pos, goal) if goal else 0
        self.progress.append(dist)
        if len(self.progress) == self.progress.maxlen and self.progress[-1] >= self.progress[0]:
            for c in self.path_hist[-6:]:
                extra[c] = extra.get(c, 0) + 6
            self.strategy_switches += 1
            self.progress.clear()
            sim.log_event("T-1000 detects lack of progress and re-routes (flank)")
        return extra

    def _search_goal(self, sim):
        last = self.known("John", 10 ** 6)
        if last and not self.checked_last:
            if self.pos == last or cheb(self.pos, last) <= 1:
                self.checked_last = True
            else:
                return last
        t = self.search_target
        if t is None or self.pos == t or sim.step_no - self.seen[t[1]][t[0]] < 3:
            cells = sim.rng.sample(self.env.open_cells, 40)
            t = max(cells, key=lambda c: (sim.step_no - self.seen[c[1]][c[0]])
                    - 0.5 * manhattan(self.pos, c))
            self.search_target = t
        return t

    def _retreat_goal(self, sim):
        tf = dist_field(self.env, [sim.t800.pos], "T-1000", uniform=True)
        occ = sim.occupied_cells(exclude=self)
        cands = [self.pos] + [n for n in self.env.neighbors(self.pos) if n not in occ]
        best = max(cands, key=lambda c: finite(tf[c[1]][c[0]]))
        return None if best == self.pos else best
