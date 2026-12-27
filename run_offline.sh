#!/usr/bin/env bash
# Primary offline launcher for the Cosmos Bionics Exoskeleton Digital Twin.
# Starts the primary Physiotherapist Web Cockpit (FastAPI) and optional services
# on separate local ports, and cleanly shuts down every spawned process on Ctrl+C.

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

PYTHON="$PROJECT_ROOT/.venv/bin/python"
STREAMLIT="$PROJECT_ROOT/.venv/bin/streamlit"
DB_PATH="$PROJECT_ROOT/data/exo_digital_twin.db"
COMPONENTS_DIR="$PROJECT_ROOT/src/ui/components"
LOG_DIR="${TMPDIR:-/tmp}/exo-digital-twin-logs"

# Configurable ports (override via environment variables if needed)
WEB_PORT="${WEB_PORT:-8080}"
COCKPIT_PORT="${COCKPIT_PORT:-8501}"
HARDWARE_PORT="${HARDWARE_PORT:-8502}"
AI_PORT="${AI_PORT:-8503}"
VIEWER_3D_PORT="${VIEWER_3D_PORT:-8000}"
UNITY_PORT="${UNITY_PORT:-8765}"
OLLAMA_PORT="${OLLAMA_PORT:-11434}"

WITH_OLLAMA=0
WITH_UNITY=0
WITH_STREAMLIT=0
WITH_HARDWARE_PREVIEW=0
WITH_AI_PANEL=0
WITH_3D=1

usage() {
  cat <<EOF
Usage: ./run_offline.sh [options]

Starts the Cosmos Bionics Digital Twin environment locally (100% offline).

Default services:
  - Physiotherapist Web Cockpit (FastAPI)        http://127.0.0.1:${WEB_PORT}
  - Offline 3D Exoskeleton Twin (Three.js)       http://127.0.0.1:${VIEWER_3D_PORT}/exo_replay_3d.html

Options:
  --with-ollama     Start 'ollama serve' if installed and not already running on port ${OLLAMA_PORT}
  --with-unity      Also start the Unity 3D HTTP bridge on http://127.0.0.1:${UNITY_PORT}/
  --with-streamlit  Also start the legacy Streamlit apps (ports ${COCKPIT_PORT}, ${HARDWARE_PORT}, ${AI_PORT})
  --no-3d           Skip the standalone offline 3D Exoskeleton Twin HTTP server (port ${VIEWER_3D_PORT})
  -h, --help        Show this help message

Environment overrides:
  WEB_PORT, COCKPIT_PORT, HARDWARE_PORT, AI_PORT, VIEWER_3D_PORT, UNITY_PORT, OLLAMA_PORT
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-ollama)    WITH_OLLAMA=1 ;;
    --with-unity)     WITH_UNITY=1 ;;
    --with-streamlit) WITH_STREAMLIT=1; WITH_HARDWARE_PREVIEW=1; WITH_AI_PANEL=1 ;;
    --no-preview)     WITH_HARDWARE_PREVIEW=0 ;;
    --no-ai)          WITH_AI_PANEL=0 ;;
    --no-3d)          WITH_3D=0 ;;
    -h|--help)        usage; exit 0 ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

# Pre-flight checks
if [[ ! -x "$PYTHON" ]]; then
  echo "[ERROR] Virtual environment not found or incomplete at $PROJECT_ROOT/.venv" >&2
  echo "        Expected executable python in .venv/bin/" >&2
  exit 1
fi

if [[ ! -f "$DB_PATH" ]]; then
  echo "[ERROR] Database not found at $DB_PATH" >&2
  exit 1
fi

mkdir -p "$LOG_DIR"

declare -a PIDS=()
declare -a NAMES=()

cleanup() {
  local exit_code=$?
  trap - EXIT INT TERM
  if [[ ${#PIDS[@]} -gt 0 ]]; then
    echo ""
    echo "Shutting down started services..."
    for pid in "${PIDS[@]}"; do
      if kill -0 "$pid" 2>/dev/null; then
        kill "$pid" 2>/dev/null || true
      fi
    done
    # Give processes a moment to exit gracefully
    for _ in $(seq 1 10); do
      local any_alive=0
      for pid in "${PIDS[@]}"; do
        if kill -0 "$pid" 2>/dev/null; then
          any_alive=1
          break
        fi
      done
      [[ $any_alive -eq 0 ]] && break
      sleep 0.2
    done
    for pid in "${PIDS[@]}"; do
      if kill -0 "$pid" 2>/dev/null; then
        kill -9 "$pid" 2>/dev/null || true
      fi
    done
  fi
  exit "$exit_code"
}
trap cleanup EXIT INT TERM

port_is_open() {
  local port="$1"
  "$PYTHON" -c "
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(0.4)
try:
    s.connect(('127.0.0.1', int(sys.argv[1])))
    sys.exit(0)
except OSError:
    sys.exit(1)
finally:
    s.close()
" "$port"
}

wait_for_port() {
  local name="$1"
  local port="$2"
  local pid="$3"
  local log_file="$4"
  local retries=40

  for _ in $(seq 1 "$retries"); do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "[FAIL] $name exited early. Last log lines ($log_file):" >&2
      tail -n 20 "$log_file" >&2 || true
      return 1
    fi
    if port_is_open "$port"; then
      return 0
    fi
    sleep 0.25
  done

  echo "[WARN] $name (pid $pid) is still starting on port $port (log: $log_file)" >&2
  return 0
}

start_service() {
  local name="$1"
  local port="$2"
  local url="$3"
  local log_file="$4"
  shift 4

  if port_is_open "$port"; then
    echo "[SKIP] $name — port $port is already in use ($url)"
    return 0
  fi

  "$@" >"$log_file" 2>&1 &
  local pid=$!
  PIDS+=("$pid")
  NAMES+=("$name")

  wait_for_port "$name" "$port" "$pid" "$log_file"
  echo "[ OK ] $name — $url (pid $pid)"
}

echo "================================================================"
echo " Cosmos Bionics Exoskeleton Digital Twin — Offline Launcher"
echo " Logs: $LOG_DIR"
echo "================================================================"

# 1. Optional Ollama local LLM server
if port_is_open "$OLLAMA_PORT"; then
  echo "[ OK ] Ollama LLM server — already running on http://127.0.0.1:${OLLAMA_PORT}"
elif [[ $WITH_OLLAMA -eq 1 ]]; then
  if command -v ollama >/dev/null 2>&1; then
    start_service \
      "Ollama LLM server" \
      "$OLLAMA_PORT" \
      "http://127.0.0.1:${OLLAMA_PORT}" \
      "$LOG_DIR/ollama.log" \
      ollama serve
  else
    echo "[WARN] --with-ollama specified, but 'ollama' is not in PATH."
    echo "       AI 5 copilot will use answer_cache.json / extractive fallback."
  fi
else
  echo "[INFO] Ollama is not running (AI 5 copilot uses answer_cache.json / extractive fallback)."
  echo "       Pass --with-ollama to start it automatically."
fi

# 2. Primary Physiotherapist Web Cockpit (FastAPI)
start_service \
  "Web Cockpit (FastAPI)" \
  "$WEB_PORT" \
  "http://127.0.0.1:${WEB_PORT}" \
  "$LOG_DIR/web_cockpit.log" \
  "$PYTHON" -m uvicorn src.web.app:app \
    --host 127.0.0.1 \
    --port "$WEB_PORT"

# 3. Optional Legacy Streamlit Cockpits (--with-streamlit)
if [[ $WITH_STREAMLIT -eq 1 && -x "$STREAMLIT" ]]; then
  start_service \
    "Clinical Cockpit (Streamlit)" \
    "$COCKPIT_PORT" \
    "http://127.0.0.1:${COCKPIT_PORT}" \
    "$LOG_DIR/cockpit.log" \
    "$STREAMLIT" run "$PROJECT_ROOT/src/ui/app.py" \
      --server.address 127.0.0.1 \
      --server.port "$COCKPIT_PORT" \
      --server.headless true \
      --browser.gatherUsageStats false

  if [[ $WITH_HARDWARE_PREVIEW -eq 1 ]]; then
    start_service \
      "Hardware Health Tab (M5-4)" \
      "$HARDWARE_PORT" \
      "http://127.0.0.1:${HARDWARE_PORT}" \
      "$LOG_DIR/hardware_preview.log" \
      "$STREAMLIT" run "$PROJECT_ROOT/scripts/preview_tab_hardware.py" \
        --server.address 127.0.0.1 \
        --server.port "$HARDWARE_PORT" \
        --server.headless true \
        --browser.gatherUsageStats false
  fi

  if [[ $WITH_AI_PANEL -eq 1 ]]; then
    start_service \
      "AI 4 & AI 5 Copilot (M1-1..4)" \
      "$AI_PORT" \
      "http://127.0.0.1:${AI_PORT}" \
      "$LOG_DIR/ai4_ai5.log" \
      "$STREAMLIT" run "$PROJECT_ROOT/scripts/preview_ai4_ai5.py" \
        --server.address 127.0.0.1 \
        --server.port "$AI_PORT" \
        --server.headless true \
        --browser.gatherUsageStats false
  fi
fi

# 5. Offline 3D Exoskeleton Twin (M3-2)
if [[ $WITH_3D -eq 1 ]]; then
  start_service \
    "3D Exoskeleton Twin (M3-2)" \
    "$VIEWER_3D_PORT" \
    "http://127.0.0.1:${VIEWER_3D_PORT}/exo_replay_3d.html" \
    "$LOG_DIR/viewer_3d.log" \
    "$PYTHON" -m http.server "$VIEWER_3D_PORT" \
      --bind 127.0.0.1 \
      --directory "$COMPONENTS_DIR"
fi

# 5. Optional Unity 3D Digital Twin HTTP Bridge
if [[ $WITH_UNITY -eq 1 ]]; then
  start_service \
    "Unity HTTP Bridge" \
    "$UNITY_PORT" \
    "http://127.0.0.1:${UNITY_PORT}/" \
    "$LOG_DIR/unity_bridge.log" \
    "$PYTHON" -m src.gait.unity_bridge --serve --port "$UNITY_PORT"
fi

if [[ ${#PIDS[@]} -eq 0 ]]; then
  echo "No new services were started (all requested ports were already active)."
  exit 0
fi

echo "----------------------------------------------------------------"
echo "All requested services are up. Press Ctrl+C to stop them."
echo "----------------------------------------------------------------"

# Keep running until interrupted or a started process exits
wait -n "${PIDS[@]}" || true
echo "[INFO] A service stopped; shutting down remaining services."
