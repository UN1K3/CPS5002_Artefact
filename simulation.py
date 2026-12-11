"""Simulation engine: tick loop, termination, metrics and logging."""
from __future__ import annotations
import csv
import json
import random

from agents import John, T800, T1000, cheb
from environment import Environment, SAFE, HAZARD
from pathfinding import dist_field
from config import HAZARD_DAMAGE, COMM_RANGE


class Simulation:
    """One run. Each step: environment update -> every agent perceives, decides,
    acts -> environmental consequences (hazard damage) -> metrics -> termination."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.env = Environment(cfg, random.Random(cfg.seed))
        self.rng = random.Random(cfg.seed + 10_000)      # combat / search randomness
        self.john = John("John", self.env.john_start, cfg)
        self.t800 = T800("T-800", self.env.t800_start, cfg)
        self.t1000 = T1000("T-1000", self.env.t1000_start, cfg, self.env)
        self.agents = [self.john, self.t800, self.t1000]
        self.step_no = 0
        self.done = False
        self.outcome = None
        self.events: list[tuple[int, str]] = []
        self.decision_log: list[dict] = []
        self.history: list[dict] = []
        self._gf, self._gf_version = None, -1
        # metrics state
        self.encounters = self.evasions = 0
        self._enc_active = self._near_active = False
        self.detect_step = self.response_step = self.t800_threat_step = None
        for a in self.agents:                      # initial perception
            a.perceive(self)

    # ------------------------------------------------------------ helpers
    def occupied_cells(self, exclude=None):
        return {a.pos for a in self.agents if a.alive and a is not exclude}

    def goal_field(self):
        """Hazard-aware distance map to the safe zone (cached per terrain version)."""
        if self._gf is None or self._gf_version != self.env.version:
            self._gf = dist_field(self.env, self.env.safe_cells, "John")
            self._gf_version = self.env.version
        return self._gf

    def share_knowledge(self, agent):
        """John and the T-800 call out sightings of the T-1000 within COMM_RANGE."""
        if agent.kind == "T-1000":
            return
        other = self.t800 if agent is self.john else self.john
        if not other.alive or cheb(agent.pos, other.pos) > COMM_RANGE:
            return
        m = other.memory.get("T-1000")
        if m and (agent.memory.get("T-1000") is None or m[1] > agent.memory["T-1000"][1]):
            agent.memory["T-1000"] = m

    def log_event(self, text):
        self.events.append((self.step_no, text))

    def log_decision(self, agent, scores):
        if self.cfg.log_decisions:
            self.decision_log.append({
                "step": self.step_no, "agent": agent.name, "state": agent.state,
                "x": agent.pos[0], "y": agent.pos[1], "health": round(agent.health, 1),
                "scores": json.dumps(scores), "visible": ";".join(sorted(agent.visible))})

    # --------------------------------------------------------------- loop
    def step(self):
        if self.done:
            return
        self.step_no += 1
        for c in self.env.update(self.step_no):
            self.log_event(f"Hazard spreads to {c}")
        order = list(self.agents)
        self.rng.shuffle(order)
        for a in order:
            if a.alive:
                a.step(self)
        self._resolve_environment()
        self._record_metrics()
        self._check_termination()

    def _resolve_environment(self):
        for a in self.agents:
            if a.alive and self.env.terrain(a.pos) == HAZARD:
                dmg = HAZARD_DAMAGE[a.kind]
                a.take_damage(dmg)
                a.hazard_damage += dmg
                self.log_event(f"{a.name} burns in a hazard cell (-{dmg})")

    def _record_metrics(self):
        j, t, k = self.john, self.t800, self.t1000
        d = cheb(j.pos, k.pos) if k.alive else 99
        if d <= 2 and not self._enc_active:
            self.encounters += 1
            self._enc_active = True
            self.log_event(f"Encounter #{self.encounters}: T-1000 within {d} of John")
        elif d > 3:
            self._enc_active = False
        if d <= 3:
            self._near_active = True
        elif d >= 7 and self._near_active and j.alive:
            self.evasions += 1
            self._near_active = False
            self.log_event("John evades the T-1000")
        if self.detect_step is None and "John" in k.visible:
            self.detect_step = self.step_no
            self.log_event("T-1000 detects John")
        if self.response_step is None and t.state in ("ATTACK", "INTERCEPT", "PURSUE"):
            self.response_step = self.step_no
            self.log_event(f"T-800 first threat response: {t.state}")
        if self.t800_threat_step is None and t.known("T-1000", 12) is not None:
            self.t800_threat_step = self.step_no
        self.history.append({
            "step": self.step_no, "john_hp": j.health, "t800_hp": t.health,
            "t1000_hp": k.health, "t800_energy": round(t.energy, 1),
            "john_stamina": round(j.stamina, 1), "dist_john_t1000": d,
            "john_state": j.state, "t800_state": t.state, "t1000_state": k.state})

    def _check_termination(self):
        if not self.john.alive:
            self.outcome = "JOHN_KILLED"
        elif not self.t1000.alive:
            self.outcome = "T1000_DESTROYED"
        elif self.env.terrain(self.john.pos) == SAFE:
            self.outcome = "ESCAPED"
        elif self.step_no >= self.cfg.max_steps:
            self.outcome = "TIMEOUT"
        if self.outcome:
            self.done = True
            self.log_event(f"SIMULATION ENDS: {self.outcome}")

    def run(self):
        while not self.done:
            self.step()
        return self.summary()

    # ------------------------------------------------------------ outputs
    def summary(self):
        j, t, k = self.john, self.t800, self.t1000
        latency = (self.response_step - self.t800_threat_step
                   if self.response_step and self.t800_threat_step else None)
        return {
            "version": self.cfg.name, "seed": self.cfg.seed,
            "wall_density": self.cfg.wall_density, "outcome": self.outcome,
            "john_survived": int(j.alive), "escaped": int(self.outcome == "ESCAPED"),
            "t1000_destroyed": int(self.outcome == "T1000_DESTROYED"),
            "steps": self.step_no, "john_hp": round(j.health, 1),
            "t800_hp": round(t.health, 1), "t800_energy": round(t.energy, 1),
            "t1000_hp": round(k.health, 1), "john_distance": j.distance,
            "t800_distance": t.distance, "t1000_distance": k.distance,
            "encounters": self.encounters, "evasions": self.evasions,
            "t1000_detect_step": self.detect_step,
            "t800_first_response": self.response_step,
            "t800_response_latency": latency,
            "damage_to_john": round(j.damage_taken, 1),
            "damage_to_t1000": round(k.damage_taken, 1),
            "hazard_damage": round(sum(a.hazard_damage for a in self.agents), 1),
            "t1000_blocked_steps": k.blocked_steps,
            "t1000_revisit_ratio": round(k.revisit_ratio(), 3),
            "john_revisit_ratio": round(j.revisit_ratio(), 3),
            "t1000_strategy_switches": k.strategy_switches,
        }

    def export_logs(self, prefix):
        with open(prefix + "_decisions.csv", "w", newline="") as f:
            if self.decision_log:
                w = csv.DictWriter(f, fieldnames=list(self.decision_log[0]))
                w.writeheader()
                w.writerows(self.decision_log)
        with open(prefix + "_events.txt", "w") as f:
            for s, e in self.events:
                f.write(f"[{s:03d}] {e}\n")
        with open(prefix + "_history.csv", "w", newline="") as f:
            if self.history:
                w = csv.DictWriter(f, fieldnames=list(self.history[0]))
                w.writeheader()
                w.writerows(self.history)
