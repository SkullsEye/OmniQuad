#!/bin/bash
# Make sure the ports OmniQuad needs are free before starting it.
#   80   UI server (system/server.py)
#   5559 robot program -> UI server data channel (system/forwarder.py, bound by main.py)
#   5560 UI server -> robot program touch channel (system/input/touch.py, bound by main.py / sim.py)
#
# 1. Stops leftover OmniQuad processes from this machine (main.py / server.py / sim.py started
#    from an OmniQuad .venv), printing exactly what it stopped.
# 2. If a port is still taken by something else, prints which program holds it and exits 1.
#
# Usage: tools/free_ports.sh [ports...]   (default: 80 5559 5560)

PORTS=("$@")
[ ${#PORTS[@]} -eq 0 ] && PORTS=(80 5559 5560)

# EP_PROGRAMS limits which leftovers are stopped (the UI launcher passes "main|server" so an open
# simulator window is left alone).
PROGRAMS="${EP_PROGRAMS:-main|server|sim}"
PATTERN="^([^ ]*/)?\\.venv/bin/(python[0-9.]*|mjpython) ([^ ]* )*system/($PROGRAMS)\\.py"
PIDS=$(pgrep -f -- "$PATTERN" | grep -v -x -e "$$" -e "$PPID" || true)
if [ -n "$PIDS" ]; then
    echo "  stopping leftover OmniQuad processes:"
    for pid in $PIDS; do
        echo "    pid $pid: $(ps -o command= -p "$pid" 2>/dev/null)"
    done
    kill $PIDS 2>/dev/null
    for _ in $(seq 1 20); do
        sleep 0.25
        pgrep -f -- "$PATTERN" >/dev/null || break
    done
    pgrep -f -- "$PATTERN" >/dev/null && kill -9 $(pgrep -f -- "$PATTERN") 2>/dev/null
    sleep 0.5
fi

busy=0
for port in "${PORTS[@]}"; do
    holder=$(lsof -nP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null | tail -n +2)
    if [ -n "$holder" ]; then
        echo "  port $port is in use by another program:"
        echo "$holder" | awk '{printf "    %s (pid %s)\n", $1, $2}'
        busy=1
    elif (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
        echo "  port $port is in use by a program owned by another user (see: sudo lsof -nP -iTCP:$port)"
        busy=1
    fi
done
exit $busy
