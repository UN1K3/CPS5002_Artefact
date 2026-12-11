# CPS5002 - Terminator 2: Judgement Day (multi-agent AI simulation)

Python 3.12, standard library only (matplotlib used for plots/screenshots; tkinter for the optional GUI).
No external AI / path-finding libraries: A*, Dijkstra, line-of-sight, FSM and utility AI are all implemented here.

## Run
    python -m unittest discover -s tests -v          # 22 unit / edge-case tests
    python main.py --mode gui --version v5 --seed 1  # interactive window
    python main.py --mode headless --version v5 --seed 3
    python main.py --mode snapshots --version v1 --seed 1   # PNG screenshots + logs -> outputs/
    python experiments.py --runs 100 --jobs 1        # all experiments -> results/
    python analysis.py                               # paired McNemar tests

## Files
| File | Purpose |
|---|---|
| config.py | `Config` dataclass, agent parameters, presets v1..v5 (= development iterations) |
| environment.py | 30x30 grid, buildings, hazards (spreading), rubble, chargers, safe zone, line of sight |
| pathfinding.py | A*, Dijkstra distance fields, greedy baseline |
| agents.py | `Agent` base class, `John`, `T800`, `T1000` (perceive -> decide -> act) |
| simulation.py | tick loop, termination, metrics, decision/event logging |
| experiments.py / analysis.py | repeatable experiments, CSV/PNG output, significance tests |
| visualise.py / gui.py | matplotlib screenshots and tkinter GUI |
| tests/ | unittest suite |
| uml_diagrams.md | Mermaid + PlantUML source for draw.io |

## Versions (iterations)
v1 greedy navigation + rule agents | v2 + A* | v3 + T-800 utility AI (interception, energy)
v4 + John utility AI | v5 + adaptive T-1000 (ambush, flank, retreat)
