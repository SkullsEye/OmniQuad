# OmniQuad - Dual-Mode Wheel-Legged Quadruped
# Author: Umar Bin Muzzafar
# Dept. of AI & Robotics, Dayananda Sagar University

"""
Headless self-check for OmniQuad leg <-> wheel switching (no window, no gamepad).

Runs the real system/sim.py control stack with the viewer replaced by a stub and drives it
with the same keys a user presses in the viewer window:

  1. settle, then WALK forward and turn right on legs
  2. press M  -> kneel onto the knee wheels and tuck the shins (legs -> wheels)
  3. drive forward and turn right on wheels (same arrow keys)
  4. press M  -> unfold the shins and stand up (wheels -> legs)
  5. WALK forward again

Checks: robot stays upright, no NaNs, it moves the right way in both modes, the rubber balls
are off the ground while rolling and back on the ground after standing, wheel speeds are zero
while walking, and all threads exit.

Usage (from src/):  .venv/bin/python tools/check_wheels.py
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

UP, DOWN, LEFT, RIGHT = 265, 264, 263, 262
STOP, WALK, KEY_M = ord("/"), ord(";"), ord("M")
FPS = 100  # sim steps per second (timestep 0.010)

APP = {}
log = {}
fails = []


def body_pose(data):
    pos = data.qpos[:3].copy()
    yaw = np.degrees(np.arctan2(data.xmat[1].reshape(3, 3)[1, 0], data.xmat[1].reshape(3, 3)[0, 0]))
    return pos, yaw


def geom_ids(model, suffix):
    out = []
    for g in range(model.ngeom):
        b = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, model.geom_bodyid[g]) or ""
        if b.endswith(suffix):
            out.append(g)
    return out


def snapshot(tag):
    app = APP["app"]
    m, d = app.simulation.model, app.simulation.data
    pos, yaw = body_pose(d)
    feet = [g for g in geom_ids(m, "_lower_leg") if m.geom_dataid[g] == mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_MESH, "foot")]
    wheels = [g for g in geom_ids(m, "_wheel") if m.geom_type[g] == mujoco.mjtGeom.mjGEOM_CYLINDER]
    log[tag] = dict(
        pos=pos, yaw=yaw,
        state=str(app.motion.get_motion_state()),
        feet_z=[round(float(d.geom_xpos[g][2]), 3) for g in feet],
        wheel_z=[round(float(d.geom_xpos[g][2]), 3) for g in wheels],
        up=float(d.xmat[1].reshape(3, 3)[2, 2]),
        wheel_cmd=app.motion.get_wheel_velocities(),
        body_z=round(float(d.xpos[1][2]), 3),
    )
    if os.environ.get("CHECK_DEBUG"):
        wv = [round(float(d.qvel[m.jnt_dofadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n + '_wheel')]]), 2) for n in ("front_left", "front_right", "back_left", "back_right")]
        con = sorted({(mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, m.geom_bodyid[c.geom1]) or "world") + "/" + (mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, m.geom_bodyid[c.geom2]) or "world") for c in d.contact[:d.ncon]})
        print(f"    wheel_cmd={ {str(k): round(v, 2) for k, v in log[tag]['wheel_cmd'].items()} } wheel_qvel={wv} ctrl={np.round(d.ctrl[12:], 2)} act_force={np.round(d.actuator_force[12:], 3)}")
        print(f"    contacts={con}")
    print(f"[check_wheels] {tag:16s} state={log[tag]['state']:16s} body_z={log[tag]['body_z']:.3f} "
          f"feet_z={log[tag]['feet_z']} wheel_z={log[tag]['wheel_z']} up={log[tag]['up']:.3f} yaw={yaw:.1f}")


# (step, action) script; actions are key presses or snapshot tags
SCRIPT = {}
def at(sec, *actions):
    SCRIPT.setdefault(int(sec * FPS), []).extend(actions)

at(12, "settled", UP, UP)              # walking, half speed forward
at(18, "walk_end", STOP)
at(19, "turn_start", RIGHT, RIGHT)
at(23, "turn_end", STOP)
at(24, "pre_wheels", KEY_M)            # legs -> wheels
at(29, "on_wheels", UP, UP)
at(35, "roll_end", STOP)
at(36, "wturn_start", RIGHT, RIGHT, RIGHT, RIGHT)   # full turn
at(40, "wturn_end", STOP)
at(41, "pre_legs", KEY_M)              # wheels -> legs
at(46, "on_legs", WALK)
at(48, "walk2_start", UP, UP)
at(54, "walk2_end", STOP)
END = 55 * FPS


class StubViewer:
    def __init__(self, model, data, key_callback=None):
        self.n = 0
        self.key_callback = key_callback
        self.opt = types.SimpleNamespace(flags=[0] * 64)

    def is_running(self):
        self.n += 1
        for a in SCRIPT.get(self.n, []):
            if isinstance(a, str):
                snapshot(a)
            else:
                self.key_callback(a)
        if os.environ.get("CHECK_DEBUG") and "app" in APP and 2850 < self.n < 3600 and self.n % 100 == 0:
            a = APP["app"]
            print("   dbg", self.n, a.motion.get_motion_state(), a.motion.get_wheel_velocities().get("FL"), a.motion.motion_parameters.forward_velocity, a._active_source().__class__.__name__, a.simulation.data.ctrl[12:])
        if "app" in APP and self.n % 50 == 0:
            st = APP["app"].motion.get_motion_state()
            w = APP["app"].motion.get_wheel_velocities()
            if str(st) != "wheel" and any(abs(v) > 1e-9 for v in w.values()):
                fails.append(f"wheels commanded while {st}")
        return self.n < END

    def sync(self):
        pass


mujoco.viewer.launch_passive = lambda m, d, key_callback=None: StubViewer(m, d, key_callback)

import sim  # noqa: E402

app = sim.Main()
APP["app"] = app
try:
    app.run()
finally:
    data = app.simulation.data
    app.shutdown()


def fwd(a, b):
    """distance moved along the robot's heading at snapshot a"""
    yaw = np.radians(log[a]["yaw"])
    heading = APP["heading_axis"](yaw)
    return float(np.dot(log[b]["pos"][:2] - log[a]["pos"][:2], heading))


# Robot "forward" in the model's world frame, measured from the first walk.
d0 = log["walk_end"]["pos"][:2] - log["settled"]["pos"][:2]
yaw0 = np.radians(log["settled"]["yaw"])
ang = np.arctan2(d0[1], d0[0]) - yaw0
APP["heading_axis"] = lambda yaw: np.array([np.cos(yaw + ang), np.sin(yaw + ang)])

walk1 = float(np.linalg.norm(d0))
turn_legs = log["turn_end"]["yaw"] - log["turn_start"]["yaw"]
roll = fwd("on_wheels", "roll_end")
turn_wheels = log["wturn_end"]["yaw"] - log["wturn_start"]["yaw"]
walk2 = fwd("walk2_start", "walk2_end")
alive = [t.name for t in threading.enumerate() if t is not threading.main_thread() and not t.daemon]
nan = bool(np.isnan(data.qpos).any())
min_up = min(v["up"] for v in log.values())

print(f"\n[check_wheels] MuJoCo {mujoco.__version__}, sim time {data.time:.1f} s")
print(f"[check_wheels] legs:   walked {walk1:.2f} m in 6 s, 'right' turned yaw {turn_legs:+.1f} deg in 4 s")
print(f"[check_wheels] wheels: rolled {roll:+.2f} m forward in 6 s (half stick), full 'right' turned yaw {turn_wheels:+.1f} deg in 4 s")
print(f"[check_wheels] legs again: walked {walk2:+.2f} m forward in 6 s")
print(f"[check_wheels] lowest trunk up-axis {min_up:.3f}, NaN={nan}, leftover threads={alive}")

checks = {
    "walks on legs": walk1 > 0.10,
    "kneels into wheel mode": log["on_wheels"]["state"] == "wheel",
    "rubber balls off the ground while rolling": min(log["roll_end"]["feet_z"]) > 0.08,
    "wheels on the ground while rolling": max(log["roll_end"]["wheel_z"]) < 0.050,
    "rolls forward": roll > 0.5,
    "wheel turn matches leg turn direction": np.sign(turn_wheels) == np.sign(turn_legs) and abs(turn_wheels) > 20,
    "stands back up to pose": log["on_legs"]["state"] == "pose",
    "balls back on the ground": max(log["on_legs"]["feet_z"]) < 0.025,
    "walks forward again": walk2 > 0.10,
    "stays upright": min_up > 0.9,
    "no NaN": not nan,
    "no wheel drive outside wheel mode": not fails,
    "threads exit": not alive,
}
for k, v in checks.items():
    print(f"[check_wheels] {'ok  ' if v else 'FAIL'} {k}")
ok = all(checks.values())
print("[check_wheels] PASS" if ok else "[check_wheels] FAIL")
sys.exit(0 if ok else 1)
