# OmniQuad - Dual-Mode Wheel-Legged Quadruped
# Author: Umar Bin Muzzafar
# Dept. of AI & Robotics, Dayananda Sagar University

"""
Headless self-check for the OmniQuad simulation (no window, no gamepad).

Runs the real system/sim.py control stack with the viewer replaced by a stub:
  1. lets the robot settle in the walking state for 15 s of sim time,
  2. presses "forward" twice (via the same key callback the viewer uses),
  3. walks for 9 s, then checks it moved forward, stayed upright, and had no NaNs,
  4. shuts down and confirms all threads exit.

Usage (from src/):  .venv/bin/python tools/check_sim.py
"""
import os
import sys
import threading
import types

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "system"))

import mujoco
import mujoco.viewer

marks = {}


class StubViewer:
    def __init__(self, model, data, key_callback=None):
        self.n = 0
        self.data = data
        self.key_callback = key_callback
        self.opt = types.SimpleNamespace(flags=[0] * 64)

    def is_running(self):
        self.n += 1
        if self.n == 1500:
            marks["start"] = self.data.qpos[:3].copy()
            self.key_callback(265)
            self.key_callback(265)
        if self.n == 2400:
            marks["end"] = self.data.qpos[:3].copy()
        return self.n < 2500

    def sync(self):
        pass


mujoco.viewer.launch_passive = lambda m, d, key_callback=None: StubViewer(m, d, key_callback)

import sim  # noqa: E402  (imported after the stub is installed)

app = sim.Main()
try:
    app.run()
finally:
    data = app.simulation.data
    app.shutdown()

moved = float(np.linalg.norm(marks["end"][:2] - marks["start"][:2]))
up = data.xmat[1].reshape(3, 3)[:, 2]
nan = bool(np.isnan(data.qpos).any())
alive = [t.name for t in threading.enumerate() if t is not threading.main_thread() and not t.daemon]

print(f"\n[check_sim] MuJoCo {mujoco.__version__}, sim time {data.time:.1f} s")
print(f"[check_sim] walked {moved:.2f} m in 9 s, trunk up-axis {np.round(up, 3)}, NaN={nan}, leftover threads={alive}")

ok = moved > 0.15 and up[2] > 0.95 and not nan and not alive
print("[check_sim] PASS" if ok else "[check_sim] FAIL")
sys.exit(0 if ok else 1)
