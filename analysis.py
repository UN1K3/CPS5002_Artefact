"""Paired significance tests on the experiment output (same seeds => paired data).

Usage: python analysis.py        (run after experiments.py)
Exact two-sided McNemar test on John-survival; also prints mean paired differences.
"""
import csv
import math


def load(path):
    out = {}
    with open(path) as f:
        for r in csv.DictReader(f):
            out.setdefault(r["label"], {})[int(r["seed"])] = r
    return out


def mcnemar_exact(b, c):
    """Two-sided exact p-value for discordant counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def compare(data, a, b, field="john_survived"):
    ra, rb = data[a], data[b]
    seeds = sorted(set(ra) & set(rb))
    only_a = sum(1 for s in seeds if int(ra[s][field]) == 1 and int(rb[s][field]) == 0)
    only_b = sum(1 for s in seeds if int(ra[s][field]) == 0 and int(rb[s][field]) == 1)
    p = mcnemar_exact(only_a, only_b)
    print(f"{a:28s} vs {b:28s} [{field}] only-A={only_a:3d} only-B={only_b:3d}  p={p:.4f}")


if __name__ == "__main__":
    e1 = load("results/exp1_raw.csv")
    print("== Experiment 1 (urban): consecutive iterations ==")
    for a, b in (("v1-urban", "v2-urban"), ("v2-urban", "v3-urban"),
                 ("v3-urban", "v4-urban"), ("v4-urban", "v5-urban")):
        compare(e1, a, b)
    print("\n-- escape outcome (v1 -> v2) --")
    compare(e1, "v1-urban", "v2-urban", "escaped")
    e3 = load("results/exp3_raw.csv")
    print("\n== Experiment 3 (ablations vs full v5, dense map) ==")
    for lab in ("no interception", "no energy awareness", "John basic",
                "T-800 follow", "T-1000 fsm", "greedy navigation"):
        compare(e3, "full v5", lab)
    e2 = load("results/exp2_raw.csv")
    print("\n== Experiment 2 ==")
    compare(e2, "T800=follow/T1000=adaptive", "T800=utility/T1000=adaptive")
    compare(e2, "T800=fsm/T1000=adaptive", "T800=utility/T1000=adaptive")
    compare(e2, "T800=utility/T1000=fsm", "T800=utility/T1000=adaptive")
