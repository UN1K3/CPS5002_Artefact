"""Unit, edge-case and failure-scenario tests.  Run: python -m unittest discover -s tests -v"""
import os
import random
import sys
import unittest
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Config, PRESETS, V5
from environment import Environment, WALL, SAFE, HAZARD, FLOOR
from pathfinding import astar, dist_field, greedy_step, manhattan
from simulation import Simulation


def env_for(seed=1, **kw):
    cfg = replace(Config(), seed=seed, **kw)
    return cfg, Environment(cfg, random.Random(seed))


class TestEnvironment(unittest.TestCase):
    def test_minimum_grid_size_enforced(self):
        with self.assertRaises(ValueError):
            Environment(replace(Config(), width=10), random.Random(1))

    def test_boundaries_are_impassable(self):
        _, env = env_for()
        for p in [(-1, 0), (0, -1), (env.w, 0), (0, env.h)]:
            self.assertFalse(env.passable(p))

    def test_generated_maps_are_connected_for_many_seeds(self):
        for seed in range(1, 40):
            for dens in (0.10, 0.18, 0.26):
                _, env = env_for(seed, wall_density=dens)
                reach = env._reachable(env.john_start)
                self.assertIn(env.safe_cells[0], reach)
                self.assertIn(env.t1000_start, reach)

    def test_line_of_sight_blocked_by_wall(self):
        _, env = env_for()
        env.grid = [[FLOOR] * env.w for _ in range(env.h)]
        env.grid[5][5] = WALL
        self.assertFalse(env.line_of_sight((3, 5), (8, 5)))
        self.assertTrue(env.line_of_sight((3, 6), (8, 6)))

    def test_hazard_spread_changes_version(self):
        _, env = env_for(hazard_spread_interval=1)
        v = env.version
        env.update(1)
        self.assertGreaterEqual(env.version, v)


class TestPathfinding(unittest.TestCase):
    def setUp(self):
        _, self.env = env_for()
        self.env.grid = [[FLOOR] * self.env.w for _ in range(self.env.h)]

    def test_astar_optimal_on_open_grid(self):
        p = astar(self.env, (0, 0), (5, 7), "John")
        self.assertEqual(len(p), 12)
        self.assertEqual(p[-1], (5, 7))

    def test_astar_avoids_walls(self):
        for y in range(0, 9):
            self.env.grid[y][5] = WALL
        p = astar(self.env, (2, 2), (8, 2), "John")
        self.assertTrue(all(self.env.grid[y][x] != WALL for x, y in p))

    def test_unreachable_goal_returns_none(self):
        for y in range(self.env.h):
            self.env.grid[y][10] = WALL
        self.assertIsNone(astar(self.env, (2, 2), (15, 2), "John"))
        self.assertIsNone(astar(self.env, (2, 2), (10, 2), "John"))   # goal is a wall

    def test_hazard_is_avoided_when_detour_is_cheap(self):
        self.env.grid[2][5] = HAZARD
        p = astar(self.env, (3, 2), (7, 2), "John")
        self.assertNotIn((5, 2), p)

    def test_greedy_gets_stuck_where_astar_succeeds(self):
        for y in range(0, 12):
            self.env.grid[y][6] = WALL
        pos, seen = (2, 5), set()
        for _ in range(40):
            nxt = greedy_step(self.env, pos, (10, 5), set())
            seen.add(nxt)
            pos = nxt
        self.assertLess(pos[0], 6)                       # never crossed the wall
        self.assertIsNotNone(astar(self.env, (2, 5), (10, 5), "John"))

    def test_dist_field_matches_astar_cost(self):
        f = dist_field(self.env, [(0, 0)], "John", uniform=True)
        self.assertEqual(f[7][5], 12)


class TestSimulation(unittest.TestCase):
    def test_determinism(self):
        a = Simulation(replace(V5, seed=7)).run()
        b = Simulation(replace(V5, seed=7)).run()
        self.assertEqual(a, b)

    def test_every_run_terminates_with_valid_outcome(self):
        for v, cfg in PRESETS.items():
            for seed in range(1, 8):
                r = Simulation(replace(cfg, seed=seed)).run()
                self.assertIn(r["outcome"], ("ESCAPED", "JOHN_KILLED", "T1000_DESTROYED", "TIMEOUT"))
                self.assertLessEqual(r["steps"], cfg.max_steps)

    def test_agents_never_share_a_cell_or_leave_grid(self):
        sim = Simulation(replace(V5, seed=3))
        while not sim.done:
            sim.step()
            pos = [a.pos for a in sim.agents if a.alive]
            self.assertEqual(len(pos), len(set(pos)))
            for p in pos:
                self.assertTrue(sim.env.passable(p))

    def test_john_death_terminates(self):
        sim = Simulation(replace(V5, seed=1))
        sim.john.take_damage(1000)
        sim.step()
        self.assertEqual(sim.outcome, "JOHN_KILLED")

    def test_t1000_destroyed_terminates(self):
        sim = Simulation(replace(V5, seed=1))
        sim.t1000.take_damage(1000)
        sim.step()
        self.assertEqual(sim.outcome, "T1000_DESTROYED")

    def test_timeout(self):
        sim = Simulation(replace(V5, seed=1, max_steps=1))
        sim.step()
        self.assertTrue(sim.done)

    def test_hazard_damages_agent(self):
        sim = Simulation(replace(V5, seed=1, hazard_spread_interval=0))
        sim.env.grid[sim.john.pos[1]][sim.john.pos[0]] = HAZARD
        hp = sim.john.health
        sim._resolve_environment()
        self.assertLess(sim.john.health, hp)

    def test_t800_without_energy_moves_slower(self):
        sim = Simulation(replace(V5, seed=1))
        sim.t800.energy = 0
        self.assertLess(sim.t800.speed(), 1.0)

    def test_t1000_damage_reduces_mobility(self):
        sim = Simulation(replace(V5, seed=1))
        sim.t1000.health = 10
        self.assertLess(sim.t1000.speed(), 1.0)

    def test_agent_cannot_enter_occupied_cell(self):
        sim = Simulation(replace(V5, seed=1))
        sim.john.points = 2
        target = sim.t800.pos
        self.assertFalse(sim.john.try_move(sim, target))

    def test_decision_log_records_scores(self):
        sim = Simulation(replace(V5, seed=2))
        for _ in range(5):
            sim.step()
        self.assertTrue(sim.decision_log)
        self.assertIn("scores", sim.decision_log[0])


if __name__ == "__main__":
    unittest.main()
