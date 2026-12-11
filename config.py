"""Configuration and tunable constants for the Terminator 2 simulation.

A single frozen ``Config`` object selects which AI technique each agent uses,
so earlier and later versions of the system can be re-run under identical
conditions (needed for the before/after evidence in the report).
"""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Config:
    name: str = "v5"
    # --- environment -------------------------------------------------
    width: int = 30
    height: int = 30
    seed: int = 1
    wall_density: float = 0.18          # fraction of cells covered by buildings
    hazard_blobs: int = 3               # molten-steel / fire patches
    rough_blobs: int = 4                # rubble patches (slow terrain)
    chargers: int = 2                   # T-800 recharge points
    hazard_spread_interval: int = 25    # 0 disables the changing-conditions mechanic
    max_steps: int = 300
    # --- AI techniques -----------------------------------------------
    nav: str = "astar"                  # greedy | astar
    john_mode: str = "utility"          # basic | utility
    t800_mode: str = "utility"          # follow | fsm | utility
    t1000_mode: str = "adaptive"        # chase (omniscient baseline) | fsm | adaptive
    t800_intercept: bool = True         # blocking-position interception
    t800_energy_aware: bool = True      # recharge decisions
    log_decisions: bool = True


# ---- agent parameters ------------------------------------------------
JOHN_P = dict(hp=100, vision=6, stamina=100.0, rest_gain=4.0,
              walk_cost=1.0, sprint_cost=1.5)
T800_P = dict(hp=150, vision=9, max_energy=90.0, start_energy=75.0,
              move_cost=0.6, idle_cost=0.1, attack_cost=3.0, charge_rate=8.0,
              dmg=18, hit=0.8, stun_chance=0.15, stun_steps=2)
T1000_P = dict(hp=100, vision=8, regen=0.4, retreat_regen=1.5,
               dmg_john=25, dmg_t800=10, hit=0.75, ambush_limit=25)
HAZARD_DAMAGE = {"John": 10, "T-800": 6, "T-1000": 12}   # per step inside hazard
COMM_RANGE = 10        # John and T-800 share sightings within this range

# ---- named presets = the development iterations ---------------------
V1 = Config(name="v1", nav="greedy", john_mode="basic", t800_mode="follow",
            t1000_mode="fsm", t800_intercept=False, t800_energy_aware=False)
V2 = replace(V1, name="v2", nav="astar")                                  # iteration 1
V3 = replace(V2, name="v3", t800_mode="utility",
             t800_intercept=True, t800_energy_aware=True)                 # iteration 2
V4 = replace(V3, name="v4", john_mode="utility")                          # iteration 3
V5 = replace(V4, name="v5", t1000_mode="adaptive")                        # iteration 4
PRESETS = {"v1": V1, "v2": V2, "v3": V3, "v4": V4, "v5": V5}

SCENARIOS = {"sparse": 0.10, "urban": 0.18, "dense": 0.26}   # wall densities
