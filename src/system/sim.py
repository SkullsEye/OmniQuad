# OmniQuad - Dual-Mode Wheel-Legged Quadruped
# Author: Umar Bin Muzzafar
# Dept. of AI & Robotics, Dayananda Sagar University

import time
import traceback
import mujoco
import mujoco.viewer
import zmq
import numpy as np
from math import radians

import os
import queue
from queue import Queue

# Run from src/ regardless of where the script is launched from.
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quadruped.interfaces import AngleUnits, LegName, JointName, MotionState, OpMode
from quadruped.motion import Motion
from quadruped.gait_planner import Gait
from quadruped.parameters.ik_parameters import IKParameters
from quadruped.parameters.motion_parameters import MotionParameters
from input.interfaces import InputCommand, InputMode
from input.gamepad import Gamepad
from input.touch import Touch

"""
    Shows the quadruped in Mujoco simulation enviroment.

    Connect the gamepad (PS4) to pose and walk the quadruped.

    Some of the control logic (retricting motions states when motors are disabled) from the live 
    quadruped (main.py) are removed due to no physical hardware (motors).
"""

# np.set_printoptions(suppress=True)


class KeyboardInput:
    """
    Keyboard driving for machines without a Linux joystick device (e.g. macOS).
    Keys are read from the MuJoCo viewer window (click the viewer first).

      Up / Down arrows  : forward / backward
      Left / Right      : turn left / right
      , / .             : strafe left / right
      /                 : stop (zero all velocities)
      [ sit   ] stand   ; walk   ' pose
      - crawl gait      = trot gait
      M                 : switch legs <-> knee wheels (same arrow keys drive in both modes)
    """

    STEP = 0.25

    def __init__(self, command_queue: Queue):
        self.command_queue = command_queue
        self.motion_parameters = MotionParameters()
        self.ik_parameters = IKParameters()
        self.active = False

    def _clamp(self, v):
        return max(-1.0, min(1.0, v))

    def key_callback(self, keycode: int):
        mp = self.motion_parameters
        self.active = True
        if keycode == 265:   # up
            mp.forward_velocity = self._clamp(mp.forward_velocity + self.STEP)
        elif keycode == 264: # down
            mp.forward_velocity = self._clamp(mp.forward_velocity - self.STEP)
        elif keycode == 263: # left  (positive angular velocity turns the robot right, measured in sim)
            mp.angular_velocity = self._clamp(mp.angular_velocity - self.STEP)
        elif keycode == 262: # right
            mp.angular_velocity = self._clamp(mp.angular_velocity + self.STEP)
        elif keycode == ord(','):   # positive lateral velocity strafes the robot left (measured in sim)
            mp.lateral_velocity = self._clamp(mp.lateral_velocity + self.STEP)
        elif keycode == ord('.'):
            mp.lateral_velocity = self._clamp(mp.lateral_velocity - self.STEP)
        elif keycode == ord('/'):
            mp.forward_velocity = mp.lateral_velocity = mp.angular_velocity = 0.0
        elif keycode == ord('['):
            self.command_queue.put(InputCommand.SIT)
        elif keycode == ord(']'):
            self.command_queue.put(InputCommand.STAND)
        elif keycode == ord(';'):
            self.command_queue.put(InputCommand.WALK)
        elif keycode == ord("'"):
            self.command_queue.put(InputCommand.POSE)
        elif keycode == ord('-'):
            self.command_queue.put(InputCommand.GAIT_CRAWL)
        elif keycode == ord('='):
            self.command_queue.put(InputCommand.GAIT_TROT)
        elif keycode == ord('M'):
            self.command_queue.put(InputCommand.TOGGLE_WHEEL_MODE)
        else:
            return
        print(f"[KEYS] fwd={mp.forward_velocity:+.2f} lat={mp.lateral_velocity:+.2f} turn={mp.angular_velocity:+.2f}")


class Main:
    """
    Updated to the current input API (queue-based, same as main.py).
    The original sim.py called Input(callback=...), which no longer matches Gamepad/Touch
    and crashed on start (TypeError). Original kept as sim_original.py.
    """

    def __init__(self):

        print(f"[Main] starting")

        self.command_queue = Queue()
        self.input_mode = InputMode.GAMEPAD

        self.gamepad = Gamepad(self.command_queue)
        # PS4 gamepad is read from the Linux joystick device; skip on macOS/Windows.
        self.gamepad_available = os.path.exists("/dev/input")
        if self.gamepad_available:
            self.gamepad.start()
        else:
            # Stop the interface's background reconnect thread (it would retry /dev/input/js0 forever).
            self.gamepad.stop()
            print("[Main] no /dev/input on this OS: PS4 gamepad disabled, use keyboard in the viewer window")
        # UI touch channel (port 5560). Off by default: the web UI does not send touch commands yet, and
        # main.py (the UI's robot program) binds the same port, so leaving it off lets the simulator and
        # the UI run side by side in either order. Set OMNIQUAD_SIM_TOUCH=1 to turn it on.
        self.touch = None
        if os.environ.get("OMNIQUAD_SIM_TOUCH") == "1":
            try:
                self.touch = Touch(self.command_queue)
                self.touch.start()
            except zmq.ZMQError as e:
                self.touch = None
                print(f"[Main] UI touch channel unavailable ({e}); continuing without it")
        self.keyboard = KeyboardInput(self.command_queue)

        self.motion = Motion(op_mode=OpMode.DEV)
        self.motion.set_target_motion_state(MotionState.WALK)

        self.simulation = Simulation(key_callback=self.keyboard.key_callback)

    def process_command(self, event: InputCommand):

        if event is InputCommand.TOUCH_INPUT:
            self.input_mode = InputMode.TOUCH
        if event is InputCommand.GAMEPAD_INPUT:
            self.input_mode = InputMode.GAMEPAD

        if event is InputCommand.STAND:
            self.motion.set_target_motion_state(MotionState.STAND)

        if event is InputCommand.SIT:
            self.motion.set_target_motion_state(MotionState.SIT)

        if event is InputCommand.POSE:
            self.motion.set_target_motion_state(MotionState.POSE)

        if event is InputCommand.WALK:
            self.motion.set_target_motion_state(MotionState.WALK)

        if event is InputCommand.GAIT_CRAWL:
            self.motion.set_target_gait(Gait.CRAWL)

        if event is InputCommand.GAIT_TROT:
            self.motion.set_target_gait(Gait.TROT)

        if event is InputCommand.WHEEL_MODE:
            self.motion.set_target_motion_state(MotionState.WHEEL)

        if event is InputCommand.LEG_MODE:
            self.motion.set_target_motion_state(MotionState.POSE)

        if event is InputCommand.TOGGLE_WHEEL_MODE:
            self.motion.toggle_wheel_mode()

        print(f"[MAIN] Controller event received: {event.name}")

    def _active_source(self):
        if self.input_mode is InputMode.TOUCH and self.touch:
            return self.touch
        if self.gamepad_available and self.gamepad.is_connected():
            return self.gamepad
        return self.keyboard

    def run(self):
        while self.simulation.is_running():

            step_start = time.time()

            try:
                while True:
                    self.process_command(self.command_queue.get_nowait())
            except queue.Empty:
                pass

            source = self._active_source()
            self.motion.set_ik_parameters(source.get_ik_parameters() if hasattr(source, "get_ik_parameters") else source.ik_parameters)
            self.motion.set_motion_parameters(source.get_motion_parameters() if hasattr(source, "get_motion_parameters") else source.motion_parameters)

            if not self.motion.get_quad().get_ik_error() and not self.motion.get_quad().get_joint_angle_error():
                joint_angles = self.motion.get_quad().get_joint_angles(AngleUnits.RADIANS)
                self.simulation.tick(joint_angles, self.motion.get_wheel_velocities())

            # Delay between simulation steps.
            time_until_next_step = self.simulation.get_timestep() - (time.time() - step_start)
            if time_until_next_step > 0:
                time.sleep(time_until_next_step)

    def shutdown(self):
        if self.gamepad_available:
            self.gamepad.stop()
        if self.touch:
            self.touch.stop()
        self.motion.shutdown()


class Simulation:

    def __init__(self, key_callback=None):
        self.model = mujoco.MjModel.from_xml_path("./model/scene.xml")

        self.data = mujoco.MjData(self.model)

        keyframe = np.array(self.model.keyframe("standing").ctrl)

        self.viewer = mujoco.viewer.launch_passive(self.model, self.data, key_callback=key_callback)

        # https://mujoco.readthedocs.io/en/stable/APIreference/APItypes.html#mjtvisflag
        self.viewer.opt.flags[mujoco.mjtVisFlag.mjVIS_CONTACTPOINT] = False
        self.viewer.opt.flags[mujoco.mjtVisFlag.mjVIS_COM] = False
        self.viewer.opt.flags[mujoco.mjtVisFlag.mjVIS_CONTACTFORCE] = False

    def is_running(self):
        return self.viewer.is_running()

    def get_timestep(self):
        return self.model.opt.timestep

    # Wheel spin direction in the model: +1 if a positive joint velocity drives the robot forward.
    # Measured with tools/check_sim.py (left and right wheels face opposite ways).
    WHEEL_SIGNS = {LegName.FL: -1.0, LegName.FR: 1.0, LegName.BL: -1.0, LegName.BR: 1.0}
    WHEEL_ACTUATORS = {LegName.FL: "front_left_wheel", LegName.FR: "front_right_wheel",
                       LegName.BL: "back_left_wheel", LegName.BR: "back_right_wheel"}

    def tick(self, joint_angles, wheel_velocities=None):

        # Map joint angles from inverse kinematics to joint names of simulation model.
        target_positions = {}
        target_positions["front_left_abduction"] = joint_angles[LegName.FL][JointName.ABDUCTION]
        target_positions["front_left_hip"] = joint_angles[LegName.FL][JointName.HIP]
        target_positions["front_left_knee"] = joint_angles[LegName.FL][JointName.KNEE]
        target_positions["front_right_abduction"] = joint_angles[LegName.FR][JointName.ABDUCTION]
        target_positions["front_right_hip"] = joint_angles[LegName.FR][JointName.HIP]
        target_positions["front_right_knee"] = joint_angles[LegName.FR][JointName.KNEE]
        target_positions["back_left_abduction"] = joint_angles[LegName.BL][JointName.ABDUCTION]
        target_positions["back_left_hip"] = joint_angles[LegName.BL][JointName.HIP]
        target_positions["back_left_knee"] = joint_angles[LegName.BL][JointName.KNEE]
        target_positions["back_right_abduction"] = joint_angles[LegName.BR][JointName.ABDUCTION]
        target_positions["back_right_hip"] = joint_angles[LegName.BR][JointName.HIP]
        target_positions["back_right_knee"] = joint_angles[LegName.BR][JointName.KNEE]

        # Set all joints angles to zero to verify model matches expected zero positions of the inverse kinematics.
        #for key in target_positions.keys():
        #    target_positions[key] = radians(45)

        # Apply target positions to simulation model. Look actuators up by name: the knee wheels add
        # joints to each leg, so joint ids no longer line up with actuator ids (the old joint_id - 1).
        for key, value in target_positions.items():
            self.data.ctrl[mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_ACTUATOR, key)] = value

        # Knee wheel speeds (rad/s, positive = forward). Zero outside wheel mode, which also brakes them.
        for leg, name in self.WHEEL_ACTUATORS.items():
            speed = wheel_velocities.get(leg, 0.0) if wheel_velocities else 0.0
            self.data.ctrl[mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_ACTUATOR, name)] = speed * self.WHEEL_SIGNS[leg]

        mujoco.mj_step(self.model, self.data)

        self.viewer.sync()


###############################################################################
# Entry
###############################################################################
if __name__ == "__main__":

    main = Main()

    try:
        main.run()
    except KeyboardInterrupt:
        print("Keyboard interrupt, exiting")
    except Exception as e:
        print(str(e))
        print(traceback.format_exc())
    finally:
        main.shutdown()
