"""Matplotlib helpers for report screenshots (headless-safe)."""
from environment import FLOOR, WALL, HAZARD, ROUGH, SAFE, CHARGER

COLOURS = ["#d9d9d9", "#3b3b3b", "#e8590c", "#b08968", "#b2f2bb", "#74c0fc"]
LABELS = ["road", "building", "hazard", "rubble", "safe zone", "charger"]
STYLE = {"John": ("#1c7ed6", "o"), "T-800": ("#2b8a3e", "s"), "T-1000": ("#c92a2a", "^")}


def snapshot(sim, path, title=None, show_paths=True):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    fig, ax = plt.subplots(figsize=(7.5, 7.5))
    ax.imshow(sim.env.grid, cmap=ListedColormap(COLOURS), vmin=0, vmax=5)
    for a in sim.agents:
        colour, marker = STYLE[a.name]
        if show_paths and len(a.path_hist) > 1:
            xs, ys = zip(*a.path_hist)
            ax.plot(xs, ys, color=colour, lw=1.4, alpha=0.7)
        if a.alive:
            ax.scatter(*a.pos, s=190, c=colour, marker=marker, edgecolors="black",
                       zorder=5, label=f"{a.name} ({a.health:.0f} HP, {a.state})")
    ax.set_xticks(range(0, sim.env.w, 5))
    ax.set_yticks(range(0, sim.env.h, 5))
    ax.set_title(title or f"{sim.cfg.name} | seed {sim.cfg.seed} | step {sim.step_no}"
                 + (f" | {sim.outcome}" if sim.outcome else ""))
    handles, _ = ax.get_legend_handles_labels()
    handles += [Patch(color=c, label=l) for c, l in zip(COLOURS, LABELS)]
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def timeline(sim, path):
    """Health / energy / distance time series of one run."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    h = sim.history
    x = [r["step"] for r in h]
    fig, axes = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    for key, lab in (("john_hp", "John HP"), ("t800_hp", "T-800 HP"), ("t1000_hp", "T-1000 HP")):
        axes[0].plot(x, [r[key] for r in h], label=lab)
    axes[0].plot(x, [r["t800_energy"] for r in h], "--", label="T-800 energy")
    axes[0].set_ylabel("health / energy")
    axes[0].legend(fontsize=8)
    axes[1].plot(x, [min(r["dist_john_t1000"], 30) for r in h], color="purple")
    axes[1].set_ylabel("John-T-1000 distance")
    axes[1].set_xlabel("step")
    fig.suptitle(f"{sim.cfg.name} seed {sim.cfg.seed}: {sim.outcome}")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
