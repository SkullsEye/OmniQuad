#!/bin/bash
# OmniQuad — one-shot setup for macOS (Apple Silicon or Intel).
# Sets up: Python 3.13 venv + packages (src/.venv), then checks the MuJoCo simulator and the
# robot program in dev mode. The UI needs nothing extra: the repo ships a prebuilt copy (src/ui/dist).
#
#   bash setup_mac.sh            # Python, simulator, UI
#   bash setup_mac.sh --ui-dev   # also install Node + Yarn, only needed to EDIT the UI source
#
# Safe to re-run. Nothing outside this folder is changed except tool installs in your home folder
# (uv in ~/.local/bin, nvm/Node in ~/.nvm) when those tools are missing.

set -eo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
SRC="$REPO/src"
INSTALL_UI=0
[ "${1:-}" = "--ui-dev" ] && INSTALL_UI=1

say()  { printf "\n\033[1;36m==> %s\033[0m\n" "$*"; }
ok()   { printf "\033[1;32m  ✓ %s\033[0m\n" "$*"; }
fail() { printf "\033[1;31m  ✗ %s\033[0m\n" "$*"; exit 1; }

[ "$(uname)" = "Darwin" ] || fail "This script is for macOS. On Ubuntu follow docs/setup.md."
say "OmniQuad setup in $REPO ($(uname -m))"

# ---------------------------------------------------------------- Python 3.13
say "Python 3.13"
PY=""
if [ -n "${PYTHON_BIN:-}" ]; then
  PY="$PYTHON_BIN"
else
  for cand in python3.13 /opt/homebrew/bin/python3.13 /usr/local/bin/python3.13 \
              /Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13; do
    if command -v "$cand" >/dev/null 2>&1; then PY="$(command -v "$cand")"; break; fi
  done
fi

if [ -z "$PY" ]; then
  if ! command -v uv >/dev/null 2>&1; then
    echo "  installing uv (Python installer) into ~/.local/bin ..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
  uv python install 3.13
  PY="$(uv python find 3.13)"
fi
"$PY" -c 'import sys; assert sys.version_info[:2]==(3,13), sys.version' || fail "need Python 3.13, got: $("$PY" --version)"
ok "using $PY ($("$PY" --version))"

# ---------------------------------------------------------------- venv + packages
say "Virtual environment src/.venv"
if [ ! -x "$SRC/.venv/bin/python" ]; then
  "$PY" -m venv "$SRC/.venv"
fi
"$SRC/.venv/bin/python" -m pip install --quiet --upgrade pip
# requirements-mac.txt = requirements.txt minus Raspberry-Pi-only packages (gpiod, gpiozero, smbus, cairocffi, pipreqs tools)
"$SRC/.venv/bin/python" -m pip install --quiet -r "$SRC/requirements-mac.txt"
ok "packages installed"

# ---------------------------------------------------------------- simulator self-check
say "Checking for leftover OmniQuad programs / busy ports"
bash "$SRC/tools/free_ports.sh" 5559 5560 \
  || fail "a port OmniQuad needs is taken by another program (named above). Quit it, then re-run setup."
ok "ports 5559, 5560 free"

say "Simulator self-check (headless, ~15 s)"
( cd "$SRC" && .venv/bin/python tools/check_sim.py ) || fail "simulator check failed (see output above)"
if [ -x "$SRC/.venv/bin/mjpython" ]; then
  "$SRC/.venv/bin/mjpython" -c "import mujoco.viewer" && ok "mjpython (MuJoCo viewer launcher for macOS) works" \
    || fail "mjpython could not start. Install Python from python.org or 'brew install python@3.13', then: rm -rf src/.venv && PYTHON_BIN=\$(which python3.13) bash setup_mac.sh"
else
  fail "mjpython missing from src/.venv/bin"
fi

# ---------------------------------------------------------------- robot program (dev mode) self-check
say "Robot program (main.py --dev) self-check (~8 s)"
( cd "$SRC" && .venv/bin/python - <<'PYCHECK'
import subprocess, sys, time
p = subprocess.Popen([".venv/bin/python", "-u", "system/main.py", "--dev"],
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
time.sleep(8)
alive = p.poll() is None
p.kill()
out = p.communicate()[0]
ok = alive and "[Motion] worker thread started" in out and "Traceback" not in out
print("  main.py --dev:", "running, motion loop started" if ok else "FAILED")
if not ok:
    print(out[-3000:])
sys.exit(0 if ok else 1)
PYCHECK
) || fail "robot program failed to start in dev mode (see output above)"
ok "robot program runs in dev mode"

# ---------------------------------------------------------------- UI source tools (optional)
if [ "$INSTALL_UI" = "1" ]; then
  say "UI source tools (Node + Yarn) — only needed to edit src/ui"
  export NVM_DIR="$HOME/.nvm"
  if ! command -v node >/dev/null 2>&1; then
    if [ ! -s "$NVM_DIR/nvm.sh" ]; then
      echo "  installing nvm into ~/.nvm ..."
      curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.7/install.sh | bash
    fi
    # shellcheck disable=SC1091
    . "$NVM_DIR/nvm.sh"
    nvm install --lts
  fi
  NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
  [ "$NODE_MAJOR" -ge 20 ] || fail "Node $NODE_MAJOR is too old for this UI (need 20+). Run: nvm install --lts"
  ok "node $(node --version)"
  command -v corepack >/dev/null 2>&1 || npm install -g corepack
  export COREPACK_ENABLE_DOWNLOAD_PROMPT=0
  export COREPACK_NPM_REGISTRY="https://registry.npmjs.org"   # fetch Yarn 4.5.3 from npm (more reliable than repo.yarnpkg.com)
  ( cd "$SRC/ui" && corepack yarn install )
  ok "UI packages installed"
fi

# ---------------------------------------------------------------- done
chmod +x "$SRC/sim_mac.sh" "$SRC/ui_mac.sh" 2>/dev/null || true
say "All set."
cat <<EOF

  Run the simulator:   $SRC/sim_mac.sh
     (click the MuJoCo window, then: ↑/↓ walk, ←/→ turn, ,/. strafe, / stop,
      [ sit  ] stand  ; walk  ' pose  - crawl  = trot)

  Run the UI:          $SRC/ui_mac.sh        -> opens http://localhost
     (first time: Settings -> Server -> "Local Machine @ ws://localhost:80", then Viewer)

  Plots:               cd "$SRC" && .venv/bin/python plot/bezier_curve_plot.py

EOF
