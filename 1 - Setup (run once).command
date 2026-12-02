#!/bin/bash
cd "$(dirname "$0")"
bash ./setup_mac.sh 2>&1 | tee setup_log.txt
echo; echo "Log saved to: $(pwd)/setup_log.txt  — you can close this window."
