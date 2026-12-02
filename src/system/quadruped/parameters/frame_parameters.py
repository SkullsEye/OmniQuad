# OmniQuad - Dual-Mode Wheel-Legged Quadruped
# Author: Umar Bin Muzzafar
# Dept. of AI & Robotics, Dayananda Sagar University

from dataclasses import dataclass

"""
    Class containing frame parameters and physical joint limits.

    OmniQuad resize (Nov 2026): legs 140 -> 100 mm and body scaled x0.8 so the
    robot stays under ~3 kg for the Feetech STS3250/STS3035 serial-bus servos.
    OmniQuad originals: hip 0.036, legs 0.140/0.140, body 0.150 x 0.338.
"""

@dataclass
class FrameParameters:  

    # Frame dimensions (meters):
    # L1, distance hip pivot center of rotation to upper leg rotation joint
    hip_length = 0.029

    # L2, upper leg length between both pivot points
    upper_leg_length = 0.100

    # L3, lower leg length from pivot point to foot ground contact point
    lower_leg_length = 0.100

    # distance between left and right hip pivot center of rotation
    body_width = 0.120

    # distance between front and rear hip pivot center of rotation
    body_length = 0.270

    # distance between front and back foot centers at ground touch
    foot_length = 0.270

    # distance between left and right foot centers at ground touch
    foot_width = 0.209

    # moves the feet inside the body for stylistic positioning
    foot_internal_offset = 0.0

    # OmniQuad knee wheels (Idea 3): one wheel per leg on the knee axis, outside the leg.
    # 83 mm wheel on a 25GA-370 gear motor; the robot kneels onto these to roll.
    wheel_radius = 0.0415
    # lateral offset of the wheel centre from the leg plane (outwards)
    wheel_offset = 0.030

    # Joint bounds (degrees):
    abduction_joint_lower_bounds = -45.0
    abduction_joint_upper_bounds = 45.0
    hip_joint_lower_bounds = -100.0
    hip_joint_upper_bounds = 90.0
    knee_joint_lower_bounds = -180.0
    knee_joint_upper_bounds = 180.0
