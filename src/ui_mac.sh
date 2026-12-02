#!/bin/bash
# macOS launcher for the OmniQuad UI with live data from the simulated robot.
# Starts:  system/server.py   (serves the prebuilt UI in ui/dist on http://localhost)
#          system/main.py --dev (the robot's control program in dev mode: no motors, no hardware)
# Then opens the UI in your browser. Press Ctrl+C in this window to stop both.
#
# First time only: in the UI open Settings -> Server and pick "Local Machine @ ws://localhost:80".
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
    echo "Virtual environment not set up. Run: bash ../setup_mac.sh" >&2
    exit 1
fi
PY=".venv/bin/python"

# Stop leftovers from an earlier run and make sure ports 80, 5559, 5560 are free.
if ! EP_PROGRAMS="main|server" bash tools/free_ports.sh 80 5559 5560; then
    echo "Quit the program named above (or restart the Mac), then run this again." >&2
    exit 1
fi

"$PY" -u system/server.py > /tmp/omniquad_server.log 2>&1 &
SERVER_PID=$!
"$PY" -u system/main.py --dev > /tmp/omniquad_main.log 2>&1 &
MAIN_PID=$!
# Stop both on Ctrl+C, on kill, and when the Terminal window is closed (HUP).
trap 'echo; echo "Stopping..."; kill $MAIN_PID $SERVER_PID 2>/dev/null; wait 2>/dev/null; exit 0' INT TERM HUP

for i in $(seq 1 20); do
    curl -s -o /dev/null http://localhost/ && break
    sleep 0.5
done
if ! kill -0 $SERVER_PID 2>/dev/null; then
    echo "UI server failed to start. Log:" >&2; tail -20 /tmp/omniquad_server.log >&2; exit 1
fi
if ! kill -0 $MAIN_PID 2>/dev/null; then
    echo "Robot program failed to start. Log:" >&2; tail -20 /tmp/omniquad_main.log >&2; kill $SERVER_PID; exit 1
fi

echo "OmniQuad UI running at http://localhost"
echo "  First time: Settings -> Server -> 'Local Machine @ ws://localhost:80', then click Viewer."
echo "  Logs: /tmp/omniquad_server.log, /tmp/omniquad_main.log"
echo "  Press Ctrl+C here to stop."
open "http://localhost/settings"
wait
