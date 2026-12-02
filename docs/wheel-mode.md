# OmniQuad: Wheel-Legged Quadruped Change Log

## Try it

- **Simulator:** `2 - Run Simulator.command`. Click the viewer window, then:
  - `M` switches between legs and wheels (about 3 s).
  - The arrow keys drive in both modes: up/down to go forward and back, left/right to turn.
  - `,` and `.` strafe, but only on legs.
- **Web UI:** `3 - Run UI.command`. In the Drive panel, use **Locomotion → Legs / Wheels**
  or press `M`. W/S and A/D drive in both modes. Q/E strafe on legs only.
- **PS4 gamepad:** click the left stick (L3) to switch.
- **Self-test, no window:** run `.venv/bin/python tools/check_wheels.py` from `src/`. It walks,
  switches to wheels, rolls, turns, switches back and walks again, then prints PASS or FAIL.
  `tools/check_sim.py` (walking only) still passes too.

## How the switch works

Legs to wheels:
1. **Kneel (2.0 s).** The body lowers to 141.5 mm, which is the 100 mm thigh plus the 41.5 mm
   wheel radius. It slides back 91 mm over the planted feet until every knee wheel is under its
   hip. All four feet stay on the ground the whole time.
2. **Tuck (1.0 s).** Only the knee servos move. They fold the shins up to 70° above horizontal,
   which lifts the rubber balls to about 128 mm.

Wheels to legs runs the same steps backwards and ends in Pose. Pressing the switch again in the
middle of a change reverses it smoothly from where it is.

While on wheels the robot steers like a tank (skid steer):
- left and right wheels run at different speeds;
- full stick = 0.5 m/s commanded;
- the motor top speed is 0.65 m/s.

## Files changed

| File | What changed |
|---|---|
| `src/model/OmniQuad.xml` | Resized model: legs 100/100 mm, body x0.8, mass ≈2.9 kg. Servo torque limits (3.43 / 4.9 N·m). Four knee wheels with speed-controlled motors. Original kept as `OmniQuad_original.xml`. |
| `src/model/scene.xml` | Floor collides with the wheels too. |
| `quadruped/parameters/frame_parameters.py` | New dimensions, plus `wheel_radius` and `wheel_offset`. |
| `quadruped/parameters/ik_parameters.py` | Body travel and heights scaled to the shorter legs (neutral 0.15 m). |
| `quadruped/trajectory_planner.py` | Stride 0.07 m and step heights scaled down. |
| `quadruped/wheel_mode.py` (new) | Solves the kneel and tuck poses at start-up, interpolates the switch, and does the skid-steer maths. |
| `quadruped/motion.py` | New states `wheel_transition` and `wheel`, `toggle_wheel_mode()`, and wheel speed output. |
| `quadruped/interfaces.py`, `input/interfaces.py` | New states and the commands `wheel_mode`, `leg_mode`, `toggle_wheel_mode`. |
| `input/gamepad.py` | L3 now switches mode. |
| `motors/wheels.py` (new) | Wheel motor interface. **The hardware link is not written yet** (see below). |
| `sim.py` | Drives actuators by name, drives the wheels, and adds the `M` key. |
| `main.py` | Handles the new commands. Low-battery level is now 9.9 V for the 3S pack. |
| `ui/src/.../DriveControls.tsx`, `dataTypes.ts` | Legs/Wheels buttons, `M` key, no strafe on wheels. `ui/dist` was rebuilt. |
| `tools/check_wheels.py` (new) | The headless test above. |

A backup of every file that was overwritten is in `.ep_backup_before_wheels.tgz`.

## Not done yet / known limits

- **Wheel motor firmware.** The STM32 aux board has to read the 4 encoders and drive the
  2 × TB6612FNG boards. `motors/wheels.py` only stores the target speeds for now.
- **Servo driver.** `motors/motors.py` still talks to the old MG4010E CAN motors. The Feetech
  serial-bus servos need their own driver.
- **Turning on wheels is slow in sim:** about 25° in 4 s at full stick. The wheelbase (270 mm)
  is longer than the track (238 mm), so the wheels have to scrub sideways to turn.
- **Meshes.** The leg and body meshes are the OmniQuad STLs scaled down. They stand in for the
  redesigned servo brackets. The sim does not check whether a folded shin hits the thigh, so
  check the 70° tuck in CAD.
