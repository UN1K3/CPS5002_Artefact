"""Command-line entry point.

  python main.py --mode gui                       # interactive tkinter window
  python main.py --mode headless --version v5 --seed 3
  python main.py --mode snapshots --version v1 --seed 4   # PNG evidence for the report
"""
import argparse
import os
from dataclasses import replace

from config import PRESETS
from simulation import Simulation


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["gui", "headless", "snapshots"], default="gui")
    ap.add_argument("--version", choices=list(PRESETS), default="v5")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--density", type=float, default=None)
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()
    cfg = replace(PRESETS[a.version], seed=a.seed)
    if a.density is not None:
        cfg = replace(cfg, wall_density=a.density)

    if a.mode == "gui":
        import gui
        gui.launch(cfg)
        return

    os.makedirs(a.out, exist_ok=True)
    sim = Simulation(cfg)
    prefix = f"{a.out}/{cfg.name}_seed{cfg.seed}"
    if a.mode == "snapshots":
        from visualise import snapshot, timeline
        snapshot(sim, f"{prefix}_step000.png")
        while not sim.done:
            sim.step()
            if sim.step_no % 20 == 0:
                snapshot(sim, f"{prefix}_step{sim.step_no:03d}.png")
        snapshot(sim, f"{prefix}_final.png")
        timeline(sim, f"{prefix}_timeline.png")
    else:
        sim.run()
    sim.export_logs(prefix)
    for s, e in sim.events:
        print(f"[{s:03d}] {e}")
    print("\nSUMMARY")
    for k, v in sim.summary().items():
        print(f"  {k:24s} {v}")
    print(f"\nLogs written to {a.out}/ (prefix {cfg.name}_seed{cfg.seed})")


if __name__ == "__main__":
    main()
