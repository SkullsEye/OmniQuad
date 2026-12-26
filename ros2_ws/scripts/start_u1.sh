#!/bin/bash
# OmniQuad: start everything that runs on tak (the brain laptop).
#   ./start_u1.sh        no simulator yet: normal clock
#   ./start_u1.sh sim    simulator running on riaan: use its /clock
# Ctrl+C stops everything it started.
WS=$HOME/omniquad_ws
source /opt/ros/jazzy/setup.bash
source $WS/install/setup.bash
source $HOME/vlm-env/bin/activate        # also sets PYTHONNOUSERSITE and PYTHONPATH (2.6)
export ROS_DOMAIN_ID=42 RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
SIM=false; [ "${1:-}" = "sim" ] && SIM=true
CFG=$WS/src/omniquad_bringup/config
LOG=$HOME/omniquad_logs/$(date +%Y%m%d_%H%M%S); mkdir -p "$LOG"

# --- checks before starting
systemctl is-active --quiet ollama || { echo "Ollama is not running. Run: sudo systemctl start ollama"; exit 1; }
if [ ! -f $WS/certs/cert.pem ] || [ ! -f $WS/certs/key.pem ]; then
  echo "Missing $WS/certs/cert.pem or key.pem. On the Mac run: bash ~/omniquad-voice/robot_net.sh certs"; exit 1; fi
if pgrep -f "rosbridge_websocket|brain_node" >/dev/null; then
  echo "Already running (stop these first, Ctrl+C in their terminals):"; pgrep -af "rosbridge_websocket|brain_node"; exit 1; fi

trap 'echo; echo "Stopping everything..."; kill 0' EXIT

echo "Warming up Qwen (first load takes a few seconds)..."
curl -s http://localhost:11434/api/generate \
  -d '{"model":"qwen3-vl:4b-instruct","prompt":"hi","stream":false}' >/dev/null

ros2 launch rosbridge_server rosbridge_websocket_launch.xml port:=9090 ssl:=true \
  certfile:=$WS/certs/cert.pem keyfile:=$WS/certs/key.pem > "$LOG/rosbridge_9090.log" 2>&1 &
ros2 run rosbridge_server rosbridge_websocket --ros-args -r __node:=rosbridge_mac -p port:=9091 \
  > "$LOG/rosbridge_9091.log" 2>&1 &
sleep 5
ss -tln | grep -q ':9090 ' && echo "rosbridge 9090 (phone/web page): OK" || echo "rosbridge 9090: NOT listening, see $LOG/rosbridge_9090.log"
ss -tln | grep -q ':9091 ' && echo "rosbridge 9091 (Mac voice):     OK" || echo "rosbridge 9091: NOT listening, see $LOG/rosbridge_9091.log"

echo "Starting brain_node (sim time: $SIM). Logs in $LOG"
ros2 run omniquad_brain brain_node --ros-args -p use_sim_time:=$SIM \
  -p model:=qwen3-vl:4b-instruct -p skill_action:=/omniquad/ai_skill \
  -p config_dir:=$CFG -p prompt_file:=$WS/src/omniquad_brain/prompts/system_prompt.txt \
  -p image_topic:=/camera/image_raw/compressed -p image_compressed:=true \
  2>&1 | tee "$LOG/brain.log" &
wait
