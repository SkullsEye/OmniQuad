# OmniQuad on macOS — quick start

Upstream repo: https://github.com/skullEye/OmniQuad (commit `a4f4720`). The upstream guide (`docs/setup.md`) targets Ubuntu + Raspberry Pi; this file covers running it on a Mac.

## 1. One-time setup

Open **Terminal** and run:

```bash
bash ~/Desktop/OmniQuad/setup_mac.sh
```

It installs Python 3.13 (via `uv` if you don't already have it), creates `src/.venv` with all packages, and runs two self-checks: the simulator walks, and the robot program starts in dev mode. The UI needs no extra install (the repo ships a prebuilt copy in `src/ui/dist`). Re-running is safe. Add `--ui-dev` only if you want Node + Yarn to edit the UI source.

## 2. Run

| What | Command | Notes |
|---|---|---|
| Simulator | `~/Desktop/OmniQuad/src/sim_mac.sh` | Click the MuJoCo window, then use the keys below |
| Web UI | `~/Desktop/OmniQuad/src/ui_mac.sh` | Starts the UI server + robot program (dev mode) and opens http://localhost. **First time:** Settings → Server → "Local Machine @ ws://localhost:80", then Viewer. Ctrl+C stops both. |
| Drive from the UI | Viewer page → **Drive** panel | Hold ▲/▼ or W/S to walk, ◀/▶ or A/D to turn, Q/E to strafe. Mode: Stand / Sit / Walk / Pose; Gait: Trot / Crawl; Speed: Slow / Med / Fast. From Sit it goes Stand → Walk by itself (~5 s). In Pose the move keys tilt/twist the body. **Release** hands control back to the gamepad. |
| Plots | `cd ~/Desktop/OmniQuad/src && .venv/bin/python plot/bezier_curve_plot.py` | Also `plot/projection_plot.py` |
| Self-check | `cd ~/Desktop/OmniQuad/src && .venv/bin/python tools/check_sim.py` | Prints PASS/FAIL |

**Simulator keys:** ↑/↓ walk forward/back · ←/→ turn · `,` / `.` strafe · `/` stop · `[` sit · `]` stand · `;` walk · `'` pose · `-` crawl gait · `=` trot gait

## 3. What was changed from upstream (and why)

| File | Change |
|---|---|
| `src/system/sim.py` | **Bug fix.** Upstream `sim.py` called `Input(callback=...)`, which no longer matches the `Gamepad`/`Touch` classes, so `./sim.sh` crashed with `TypeError` on start. Rewritten to use the same command-queue pattern as `main.py`; added keyboard driving (Macs have no `/dev/input/js0` for the PS4 path); runs from any directory; exits cleanly. Original kept as `sim_original.py`. |
| `src/requirements-mac.txt` | `requirements.txt` minus Pi-only packages (`gpiod`, `gpiozero`, `smbus`, `cairocffi`, `pipreqs`, `yarg`, `docopt`). All remaining 58 have prebuilt macOS wheels for Python 3.13. |
| `src/system/hardware/bno055_driver.py` | **Bug fix.** Removed an unused `import smbus` (the driver uses `smbus2`). `smbus` is Linux-only, so `main.py --dev` crashed on import on a Mac and the UI got no data. |
| `src/sim_mac.sh`, `src/ui_mac.sh`, `setup_mac.sh` | Mac launchers — no `sudo`, and the sim uses `mjpython`, which macOS requires for MuJoCo's interactive viewer. |
| `src/tools/free_ports.sh` | Stops leftover OmniQuad programs (e.g. a UI window that was closed while running) and names any other program holding ports 80 / 5559 / 5560. Used by setup and the UI launcher. |
| `src/system/sim.py` (touch channel) | The simulator no longer opens the UI touch port (5560) unless `OMNIQUAD_SIM_TOUCH=1`, so the simulator and the UI can run at the same time in either order. |
| `src/system/input/touch.py` | **Bug fix.** Read the UI's JSON message by key (upstream used attribute access and crashed on the first message); clamp axes to ±1; convert the command text to an `InputCommand` (otherwise `main.py` silently ignored every command). Safety: zero all velocities if the UI goes quiet for ~1 s. |
| `src/system/main.py` | **Bug fix.** Start the UI input listener (upstream never called `touch.start()`), and switch input source on `touch_input` / `gamepad_input` commands. |
| `src/system/quadruped/motion.py` | **Bug fix.** The walk idle check tested forward velocity twice; turning or strafing in place now also counts as activity, so the robot doesn't drop to Pose mid-turn. |
| `src/ui/src/components/viewer/DriveControls.tsx`, `app/index.tsx`, `services/data/dataTypes.ts` | **New:** Drive panel on the Viewer page (mode, gait, hold-to-move buttons, keyboard, speed). Directions measured in the MuJoCo sim: positive turn = right, positive strafe = left. |
| `src/ui/dist/` | Rebuilt web UI (includes the Drive panel). |
| `src/system/sim.py` (keys) | Turn keys corrected: ← turns left, → turns right (measured; they were reversed). |
| `src/tools/check_sim.py` | Headless test: settles, walks forward, checks it moved, stayed upright, no NaNs, all threads exit. |
| `docs/OmniQuad_BOM.xlsx` | `docs/bom.ods` converted to Excel. |

## 4. What runs where

- **Mac:** simulator, web UI (with `main.py --dev` feeding it simulated robot state), plot scripts, editing code.
- **Where the UI's data comes from:** `main.py --dev` (the robot's control program, running on your Mac with no hardware) computes the leg poses every 10 ms → `forwarder.py` publishes them on local port 5559 → `server.py` relays them over a WebSocket → the browser draws them. **Sim** is the pose the program commands; **Live** is the pose read back from the motor encoders (all zeros without motors). On the real robot the same UI connects to `omniquad.local`.
- **Raspberry Pi only:** `main.sh` / `server.sh` / `heartbeat.sh` (they need the CAN HAT, I2C IMU, GPIO). Follow `docs/setup.md` for the Pi.
- **Windows only:** `docs/motors/LK motor tool V2.35.exe` (LingKong motor configuration over USB-UART).
- **CAD:** `cad/3D/assembly-v20.step` and the `.stl` parts open in Fusion 360 / SolidWorks / FreeCAD; PCBs are KiCad 8.

## 5. MATLAB Online

Nothing in this repo needs MATLAB — the control code is Python and the sim is MuJoCo. MATLAB is only useful if you add something on top (for example, importing the robot into Simscape/Robotics System Toolbox, which needs a URDF this repo doesn't have).
