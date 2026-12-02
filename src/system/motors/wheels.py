# OmniQuad - Dual-Mode Wheel-Legged Quadruped
# Author: Umar Bin Muzzafar
# Dept. of AI & Robotics, Dayananda Sagar University

from threading import Lock
from typing import Dict

from quadruped.interfaces import LegName

"""
    OmniQuad knee-wheel motors (4 x 25GA-370 12 V 150 RPM with encoders, driven by
    2 x TB6612FNG dual H-bridges).

    Motion calls set_speeds() every loop with rad/s per wheel (positive = drives the robot
    forward; all zero outside wheel mode, which brakes the wheels).

    Hardware link is NOT written yet: the plan is to send the four targets to the STM32
    Black Pill on the auxiliary board, which reads the four encoders and runs the speed PID
    and PWM. Until that firmware exists this class only stores the targets, so the rest of
    the stack (UI, gamepad, sim) works today.
"""

# Per-wheel direction on the real robot (set when the motors are wired). The sim has its own
# signs in sim.py because the model's left and right wheel axes face opposite ways.
WHEEL_DIRECTION = {LegName.FL: 1, LegName.FR: 1, LegName.BL: 1, LegName.BR: 1}


class Wheels:
    def __init__(self):
        self.lock = Lock()
        self.targets: Dict[LegName, float] = {leg: 0.0 for leg in LegName}
        self._warned = False

    def set_speeds(self, speeds: Dict[LegName, float]):
        with self.lock:
            self.targets = {leg: speeds.get(leg, 0.0) * WHEEL_DIRECTION[leg] for leg in LegName}
            if not self._warned and any(abs(v) > 0 for v in self.targets.values()):
                self._warned = True
                print("[Wheels] wheel targets set, but the STM32 wheel-driver link is not implemented yet")

    def get_targets(self) -> Dict[LegName, float]:
        with self.lock:
            return dict(self.targets)

    def stop(self):
        self.set_speeds({leg: 0.0 for leg in LegName})
