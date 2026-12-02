#!/bin/bash
# macOS launcher for the MuJoCo simulation (no sudo needed; uses mjpython, which macOS requires
# for MuJoCo's interactive viewer). Linux/Pi users keep using sim.sh.
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/mjpython" ]; then
    echo "Virtual environment not set up. Run: bash ../setup_mac.sh" >&2
    exit 1
fi
exec .venv/bin/mjpython system/sim.py
