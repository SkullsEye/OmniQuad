# OmniQuad

**An Autonomous Dual-Mode Wheel-Legged Quadruped Integrating VLM for Language-Guided Hybrid Locomotion**

B.Tech Capstone Project, Department of Artificial Intelligence & Robotics Engineering,
Dayananda Sagar University (Batch 2023–27)

## Team

| Name | Role |
|---|---|
| Riaan Oswal (Team Leader) | 3D design |
| Umar Bin Muzzafar | Hardware, simulation and locomotion |
| Prerna Sadnani | AI and LLM/VLM |
| Deepika Tak | Manipulation |

**Guide:** Prof. Mrunal Kumbhare, Assistant Professor

## About

OmniQuad is a 12-DOF quadruped that can walk on legs and roll on knee-mounted wheels, switching
between the two modes on command. Legs handle steps and rough ground; wheels give speed on flat
floors. A language and vision layer (LLM/VLM) is being added so the robot can follow natural
language commands. Target applications are campus guide, campus security and disaster-response support.

### Highlights

- MuJoCo simulation of the full robot, scaled for low-cost Feetech serial-bus servos
- Legs ↔ wheels switching in both directions (kneel, then tuck the shins), reversible mid-switch
- Skid-steer driving on wheels; walk, turn and strafe on legs
- Same controls in every mode: keyboard (simulator), web UI and PS4 gamepad
- Raspberry Pi based control stack written in Python

## Getting started (macOS)

1. Double-click `1 - Setup (run once).command` (details in [SETUP_MAC.md](SETUP_MAC.md)).
2. Double-click `2 - Run Simulator.command`, click the viewer window, then:
   - `M` switches between legs and wheels (about 3 s)
   - arrow keys drive in both modes; `,` and `.` strafe on legs
3. Double-click `3 - Run UI.command` for the web UI. In the Drive panel use **Locomotion → Legs / Wheels** or press `M`.
4. PS4 gamepad: click the left stick (L3) to switch modes.

Headless self-test (from `src/`): `.venv/bin/python tools/check_wheels.py` walks, switches to
wheels, rolls, turns, switches back and walks again, then prints PASS or FAIL.

How the switch works, changed files and known limits: [docs/wheel-mode.md](docs/wheel-mode.md)

## Repository layout

| Folder | Contents |
|---|---|
| `src/system` | Control stack: kinematics, gait/trajectory planner, wheel mode, inputs, hardware drivers |
| `src/model` | MuJoCo model (`OmniQuad.xml`) and scene |
| `src/ui` | Web UI (Expo/React) |
| `src/tools` | Self-test scripts |
| `docs` | BOM (INR), design notes, datasheets |
| `cad`, `pcbs`, `firmware` | Mechanical files, PCB designs, auxiliary board firmware |

## Roadmap

- Feetech servo driver and wheel motor firmware for the hardware build
- LLM/VLM integration for language-guided commands
- Locomotion training in simulation, then sim-to-real transfer

## Acknowledgements

Simulation base adapted from ElectroPup by reubenstr (https://github.com/reubenstr/ElectroPup).



