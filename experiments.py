"""Systematic experiments: version comparison, AI-technique matrix, ablations.

Usage:  python experiments.py --runs 100 --jobs 4
Every configuration is run on the SAME seeds (1..runs) so comparisons are fair.
Outputs go to ./results (raw CSV, summary CSV, PNG charts).
"""
from __future__ import annotations
import argparse
import csv
import math
import os
import statistics as st
from dataclasses import replace
from multiprocessing import Pool

from config import PRESETS, SCENARIOS, V5
from simulation import Simulation


def run_one(cfg):
    return Simulation(replace(cfg, log_decisions=False)).run()


def run_batch(label, cfg, runs, jobs, group):
    cfgs = [replace(cfg, seed=s) for s in range(1, runs + 1)]
    if jobs > 1:
        with Pool(jobs) as p:
            rows = p.map(run_one, cfgs)
    else:
        rows = [run_one(c) for c in cfgs]
    for r in rows:
        r["label"], r["group"] = label, group
    return rows


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def mean_sd(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return float("nan"), float("nan")
    return st.mean(xs), (st.stdev(xs) if len(xs) > 1 else 0.0)


def summarise(rows):
    out = []
    for label in dict.fromkeys(r["label"] for r in rows):
        rs = [r for r in rows if r["label"] == label]
        n = len(rs)
        surv = sum(r["john_survived"] for r in rs)
        lo, hi = wilson(surv, n)
        out.append({
            "label": label, "group": rs[0]["group"], "n": n,
            "survival_%": round(100 * surv / n, 1),
            "ci_lo_%": round(100 * lo, 1), "ci_hi_%": round(100 * hi, 1),
            "escaped_%": round(100 * sum(r["escaped"] for r in rs) / n, 1),
            "t1000_destroyed_%": round(100 * sum(r["t1000_destroyed"] for r in rs) / n, 1),
            "killed_%": round(100 * sum(r["outcome"] == "JOHN_KILLED" for r in rs) / n, 1),
            "timeout_%": round(100 * sum(r["outcome"] == "TIMEOUT" for r in rs) / n, 1),
            "steps_mean": round(mean_sd([r["steps"] for r in rs])[0], 1),
            "steps_sd": round(mean_sd([r["steps"] for r in rs])[1], 1),
            "john_hp_mean": round(mean_sd([r["john_hp"] for r in rs])[0], 1),
            "encounters_mean": round(mean_sd([r["encounters"] for r in rs])[0], 2),
            "evasions_mean": round(mean_sd([r["evasions"] for r in rs])[0], 2),
            "t800_energy_end": round(mean_sd([r["t800_energy"] for r in rs])[0], 1),
            "t800_latency": round(mean_sd([r["t800_response_latency"] for r in rs])[0], 1),
            "t1000_detect": round(mean_sd([r["t1000_detect_step"] for r in rs])[0], 1),
            "t1000_revisit": round(mean_sd([r["t1000_revisit_ratio"] for r in rs])[0], 3),
            "john_revisit": round(mean_sd([r["john_revisit_ratio"] for r in rs])[0], 3),
            "t1000_blocked": round(mean_sd([r["t1000_blocked_steps"] for r in rs])[0], 1),
            "damage_to_t1000": round(mean_sd([r["damage_to_t1000"] for r in rs])[0], 1),
        })
    return out


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def print_table(summary, cols):
    print(" | ".join(f"{c:>16}" for c in cols))
    for r in summary:
        print(" | ".join(f"{str(r[c]):>16}" for c in cols))


def bar_chart(summary, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    labels = [s["label"] for s in summary]
    vals = [s["survival_%"] for s in summary]
    err = [[v - s["ci_lo_%"] for v, s in zip(vals, summary)],
           [s["ci_hi_%"] - v for v, s in zip(vals, summary)]]
    fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.9), 4.5))
    ax.bar(labels, vals, yerr=err, capsize=4, color="#4dabf7")
    ax.set_ylabel("John survival rate (%)  [95% Wilson CI]")
    ax.set_ylim(0, 105)
    ax.set_title(title)
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def heatmap(matrix, rows, cols, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    im = ax.imshow(matrix, vmin=0, vmax=100, cmap="RdYlGn")
    ax.set_xticks(range(len(cols)), [f"T-1000: {c}" for c in cols])
    ax.set_yticks(range(len(rows)), [f"T-800: {r}" for r in rows])
    for i in range(len(rows)):
        for j in range(len(cols)):
            ax.text(j, i, f"{matrix[i][j]:.0f}%", ha="center", va="center")
    fig.colorbar(im, label="John survival (%)")
    ax.set_title(title)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cols = ["label", "n", "survival_%", "ci_lo_%", "ci_hi_%", "escaped_%",
            "t1000_destroyed_%", "killed_%", "timeout_%", "steps_mean"]

    # ---- Experiment 1: development iterations on 3 map densities ----
    raw = []
    for scen, dens in SCENARIOS.items():
        for v, cfg in PRESETS.items():
            raw += run_batch(f"{v}-{scen}", replace(cfg, wall_density=dens), a.runs, a.jobs, "exp1")
    write_csv(f"{a.out}/exp1_raw.csv", raw)
    s1 = summarise(raw)
    write_csv(f"{a.out}/exp1_summary.csv", s1)
    print("\n== EXPERIMENT 1: versions v1-v5 x scenarios ==")
    print_table(s1, cols)
    bar_chart([s for s in s1 if s["label"].endswith("urban")], f"{a.out}/exp1_urban.png",
              "Experiment 1: survival by version (urban map)")
    bar_chart(s1, f"{a.out}/exp1_all.png", "Experiment 1: survival by version and map density")

    # ---- Experiment 2: T-800 technique x T-1000 technique matrix (urban) ----
    raw2, t8s, t1s = [], ["follow", "fsm", "utility"], ["chase", "fsm", "adaptive"]
    for t8 in t8s:
        for t1 in t1s:
            cfg = replace(V5, t800_mode=t8, t1000_mode=t1)
            raw2 += run_batch(f"T800={t8}/T1000={t1}", cfg, a.runs, a.jobs, "exp2")
    write_csv(f"{a.out}/exp2_raw.csv", raw2)
    s2 = summarise(raw2)
    write_csv(f"{a.out}/exp2_summary.csv", s2)
    print("\n== EXPERIMENT 2: AI technique matrix ==")
    print_table(s2, cols)
    m = [[next(s["survival_%"] for s in s2 if s["label"] == f"T800={t8}/T1000={t1}")
          for t1 in t1s] for t8 in t8s]
    heatmap(m, t8s, t1s, f"{a.out}/exp2_matrix.png", "Experiment 2: John survival (%)")

    # ---- Experiment 3: ablations of the final system (dense map, stress test) ----
    base = replace(V5, wall_density=SCENARIOS["dense"], hazard_spread_interval=10)
    variants = {
        "full v5": base,
        "no interception": replace(base, t800_intercept=False),
        "no energy awareness": replace(base, t800_energy_aware=False),
        "John basic": replace(base, john_mode="basic"),
        "T-800 follow": replace(base, t800_mode="follow"),
        "T-1000 fsm": replace(base, t1000_mode="fsm"),
        "greedy navigation": replace(base, nav="greedy"),
    }
    raw3 = []
    for label, cfg in variants.items():
        raw3 += run_batch(label, cfg, a.runs, a.jobs, "exp3")
    write_csv(f"{a.out}/exp3_raw.csv", raw3)
    s3 = summarise(raw3)
    write_csv(f"{a.out}/exp3_summary.csv", s3)
    print("\n== EXPERIMENT 3: ablations (dense map, fast hazard spread) ==")
    print_table(s3, cols + ["t800_energy_end", "t800_latency"])
    bar_chart(s3, f"{a.out}/exp3_ablation.png", "Experiment 3: ablation study (dense map)")
    print(f"\nResults written to ./{a.out}/")


if __name__ == "__main__":
    main()
