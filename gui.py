"""Tkinter visualisation: grid, agents, health bars, live state panel."""
import tkinter as tk
from tkinter import ttk
from dataclasses import replace

from config import PRESETS, Config
from environment import FLOOR, WALL, HAZARD, ROUGH, SAFE, CHARGER
from simulation import Simulation

CELL = 20
COL = {FLOOR: "#d9d9d9", WALL: "#3b3b3b", HAZARD: "#e8590c",
       ROUGH: "#b08968", SAFE: "#b2f2bb", CHARGER: "#74c0fc"}
AGENT = {"John": ("#1c7ed6", "J"), "T-800": ("#2b8a3e", "8"), "T-1000": ("#c92a2a", "K")}


class App:
    def __init__(self, root, cfg: Config):
        self.root, self.cfg, self.running = root, cfg, False
        root.title("Terminator 2: Judgement Day - multi-agent AI simulation")
        top = ttk.Frame(root)
        top.pack(fill="x", padx=6, pady=4)
        ttk.Label(top, text="Version").pack(side="left")
        self.ver = ttk.Combobox(top, values=list(PRESETS), width=4, state="readonly")
        self.ver.set(cfg.name)
        self.ver.pack(side="left", padx=3)
        ttk.Label(top, text="Seed").pack(side="left")
        self.seed = tk.Spinbox(top, from_=1, to=9999, width=5)
        self.seed.delete(0, "end")
        self.seed.insert(0, cfg.seed)
        self.seed.pack(side="left", padx=3)
        for text, cmd in (("Reset", self.reset), ("Step", self.step),
                          ("Run/Pause", self.toggle)):
            ttk.Button(top, text=text, command=cmd).pack(side="left", padx=2)
        ttk.Label(top, text="Delay ms").pack(side="left", padx=(8, 0))
        self.delay = tk.Scale(top, from_=10, to=500, orient="horizontal", length=120)
        self.delay.set(80)
        self.delay.pack(side="left")
        self.canvas = tk.Canvas(root, bg="white")
        self.canvas.pack(padx=6)
        self.info = tk.Label(root, justify="left", font=("Consolas", 9), anchor="w")
        self.info.pack(fill="x", padx=6, pady=4)
        self.reset()

    def reset(self):
        self.running = False
        self.cfg = replace(PRESETS[self.ver.get()], seed=int(self.seed.get()))
        self.sim = Simulation(self.cfg)
        self.canvas.config(width=self.sim.env.w * CELL, height=self.sim.env.h * CELL)
        self.draw()

    def toggle(self):
        self.running = not self.running
        if self.running:
            self.loop()

    def loop(self):
        if self.running and not self.sim.done:
            self.step()
            self.root.after(self.delay.get(), self.loop)

    def step(self):
        self.sim.step()
        self.draw()

    def draw(self):
        c, env = self.canvas, self.sim.env
        c.delete("all")
        for y in range(env.h):
            for x in range(env.w):
                c.create_rectangle(x * CELL, y * CELL, (x + 1) * CELL, (y + 1) * CELL,
                                   fill=COL[env.grid[y][x]], outline="#bbbbbb")
        for a in self.sim.agents:
            if not a.alive:
                continue
            colour, letter = AGENT[a.name]
            x, y = a.pos
            c.create_oval(x * CELL + 2, y * CELL + 2, (x + 1) * CELL - 2, (y + 1) * CELL - 2,
                          fill=colour, outline="black")
            c.create_text(x * CELL + CELL / 2, y * CELL + CELL / 2, text=letter, fill="white")
            frac = a.health / a.max_health
            c.create_rectangle(x * CELL, y * CELL - 3, x * CELL + CELL * frac, y * CELL - 1,
                               fill="#51cf66", outline="")
        s = self.sim
        self.info.config(text=(
            f"step {s.step_no}  outcome: {s.outcome}\n"
            f"John   HP {s.john.health:5.0f} stamina {s.john.stamina:5.0f} state {s.john.state}\n"
            f"T-800  HP {s.t800.health:5.0f} energy  {s.t800.energy:5.0f} state {s.t800.state}\n"
            f"T-1000 HP {s.t1000.health:5.0f}                 state {s.t1000.state}\n"
            f"last event: {s.events[-1][1] if s.events else '-'}"))


def launch(cfg):
    root = tk.Tk()
    App(root, cfg)
    root.mainloop()
