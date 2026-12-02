# OmniQuad - Dual-Mode Wheel-Legged Quadruped
# Author: Umar Bin Muzzafar
# Dept. of AI & Robotics, Dayananda Sagar University

import io
from contextlib import redirect_stdout
from math import atan2, degrees, radians, sqrt, sin, cos
from typing import Dict, List, Tuple

from quadruped.quad import Quad
from quadruped.interfaces import LegName, JointName, AngleUnits
from quadruped.parameters.frame_parameters import FrameParameters
from quadruped.parameters.ik_parameters import IKParameters
from quadruped.parameters.motion_parameters import MotionParameters

"""
    OmniQuad wheel mode ("Idea 3": wheels on the knee axis, robot kneels to roll).

    Switching legs -> wheels (all four feet stay on the ground during phase A, so the
    robot never balances on three legs):
      A. KNEEL  - body lowers and moves back over the planted feet until each knee is
                  directly under its hip and the knee wheels touch the ground.
                  Done with the normal IK (Cartesian), so the feet do not slide.
      B. TUCK   - the knee motors fold the shins up so the rubber balls lift off the ground.
                  Done in joint space (only the knee angle changes).
    Wheels -> legs runs the same phases in reverse (B then A) and ends in POSE.

    While rolling the robot steers like a tank (skid steer): left and right wheel pairs
    run at different speeds. Lateral (strafe) input is ignored in wheel mode.
"""

# Phase durations (seconds).
KNEEL_PERIOD = 2.0
TUCK_PERIOD = 1.0

# Shin angle above horizontal when tucked (degrees). 90 would lay the shin along the
# thigh; 70 leaves clearance for the knee servo and cable loop.
TUCK_SHIN_ANGLE_DEG = 70.0

# Driving limits in wheel mode (25GA-370 150 RPM motor, 83 mm wheel -> 0.65 m/s max).
WHEEL_MAX_SPEED_RAD_S = 15.7          # 150 RPM
MAX_FORWARD_SPEED_M_S = 0.50          # at full stick
MAX_TURN_DIFF_M_S = 0.40              # wheel speed difference per side at full turn


def smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


class WheelModePlanner:
    def __init__(self):
        self.fp = FrameParameters()
        self.kneel_height = self.fp.upper_leg_length + self.fp.wheel_radius
        # horizontal distance knee -> foot when the foot is on the ground and the knee wheel too
        self.kneel_reach = sqrt(max(self.fp.lower_leg_length ** 2 - self.fp.wheel_radius ** 2, 0.0))
        self.track_width = 2 * (self.fp.body_width / 2 + self.fp.hip_length + self.fp.wheel_offset)

        self.kneel_ik = self._find_kneel_ik()
        self.kneel_angles = self._ik_angles(self.kneel_ik)
        self.tuck_angles = self._find_tuck_angles(self.kneel_angles)

    ###############################################################################
    # Pose solving (done once at start-up)
    ###############################################################################

    def _ik_angles(self, ik: IKParameters) -> Dict[LegName, Dict[JointName, float]]:
        quad = Quad()
        quad.set_body_pose_by_transform_inputs(ik, quad.get_base_foot_points())
        if quad.get_ik_error() or quad.get_joint_angle_error():
            raise RuntimeError("[WheelMode] kneel pose is not reachable with these frame parameters")
        return quad.get_joint_angles(AngleUnits.DEGREES)

    def _find_kneel_ik(self) -> IKParameters:
        """Body height = thigh + wheel radius; slide the body over the planted feet until
        every knee sits under its hip (so the thigh is vertical and carries the load)."""
        best = None
        quad = Quad()
        feet = quad.get_base_foot_points()
        for i in range(-300, 301):
            shift = i * 0.0005  # total forward translation, metres
            ik = IKParameters()
            ik.height_translation = self.kneel_height
            ik.forward_translation = shift - ik.forward_compensation
            with redirect_stdout(io.StringIO()):  # unreachable candidates print IK errors
                quad.set_body_pose_by_transform_inputs(ik, feet)
            if quad.get_ik_error() or quad.get_joint_angle_error():
                continue
            err = 0.0
            for leg, pts in quad.get_leg_coordinates().items():
                err = max(err, abs(pts[2].x - pts[1].x))
            if best is None or err < best[0]:
                best = (err, shift)
        if best is None or best[0] > 0.005:
            raise RuntimeError(f"[WheelMode] could not place knees under hips (best error {best})")
        ik = IKParameters()
        ik.height_translation = self.kneel_height
        ik.forward_translation = best[1] - ik.forward_compensation
        return ik

    def _find_tuck_angles(self, kneel: Dict[LegName, Dict[JointName, float]]):
        """Rotate only the knee until the shin points TUCK_SHIN_ANGLE_DEG above horizontal."""
        quad = Quad()
        quad.set_body_pose_by_transform_inputs(self.kneel_ik, quad.get_base_foot_points())
        tuck = {}
        for leg in LegName:
            a = kneel[leg]
            best = None
            for sign in (1, -1):
                for step in range(0, 361):
                    knee = a[JointName.KNEE] + sign * step * 0.5
                    quad.legs[leg].set_angles(radians(a[JointName.ABDUCTION]), radians(a[JointName.HIP]), radians(knee))
                    pts = quad.legs[leg].get_leg_points()
                    k, f = pts[2], pts[3]
                    shin_angle = degrees(atan2(f.z - k.z, abs(f.x - k.x)))
                    # follow the sweep only while the foot keeps rising (stay on the outside of the thigh)
                    if step > 0 and f.z < prev_z - 1e-6:
                        break
                    prev_z = f.z
                    e = abs(shin_angle - TUCK_SHIN_ANGLE_DEG)
                    if best is None or e < best[0]:
                        best = (e, knee)
            if best[0] > 1.0:
                raise RuntimeError(f"[WheelMode] could not tuck leg {leg}")
            tuck[leg] = {JointName.ABDUCTION: a[JointName.ABDUCTION], JointName.HIP: a[JointName.HIP], JointName.KNEE: best[1]}
        return tuck

    ###############################################################################
    # Runtime helpers
    ###############################################################################

    def kneel_ik_at(self, start: IKParameters, t: float) -> IKParameters:
        """IK parameters partway (t in [0,1]) between a start pose and the kneel pose."""
        s = smoothstep(t)
        ik = IKParameters()
        ik.roll = lerp(start.roll, 0.0, s)
        ik.pitch = lerp(start.pitch, 0.0, s)
        ik.yaw = lerp(start.yaw, 0.0, s)
        ik.lateral_translation = lerp(start.lateral_translation, 0.0, s)
        ik.height_translation = lerp(start.height_translation, self.kneel_ik.height_translation, s)
        ik.forward_translation = lerp(start.forward_translation, self.kneel_ik.forward_translation, s) - ik.forward_compensation
        return ik

    def tuck_angles_at(self, t: float) -> Dict[LegName, List[float]]:
        """Joint angles (degrees, [abduction, hip, knee]) partway between kneel and tuck."""
        s = smoothstep(t)
        out = {}
        for leg in LegName:
            k, u = self.kneel_angles[leg], self.tuck_angles[leg]
            out[leg] = [lerp(k[j], u[j], s) for j in (JointName.ABDUCTION, JointName.HIP, JointName.KNEE)]
        return out

    def wheel_speeds(self, mp: MotionParameters) -> Dict[LegName, float]:
        """Skid steer. Inputs in [-1, 1]; positive angular_velocity turns right (same as walking).
        Output in rad/s, positive = wheel drives the robot forward."""
        v = mp.forward_velocity * MAX_FORWARD_SPEED_M_S
        d = mp.angular_velocity * MAX_TURN_DIFF_M_S
        r = self.fp.wheel_radius
        left = max(-WHEEL_MAX_SPEED_RAD_S, min(WHEEL_MAX_SPEED_RAD_S, (v + d) / r))
        right = max(-WHEEL_MAX_SPEED_RAD_S, min(WHEEL_MAX_SPEED_RAD_S, (v - d) / r))
        # OmniQuad's leg names are mirrored relative to the robot's own left/right (Quad builds
        # LegName.FR with the front-LEFT transform). Measured in the sim: FL/BL are on the robot's
        # right side, so they get the "right" track speed.
        return {LegName.FR: left, LegName.BR: left, LegName.FL: right, LegName.BL: right}
