#!/usr/bin/env bash
#
# NimbusSupport — one-command launcher.
# Starts the backend (FastAPI on :8000) and the frontend (Vite on :5173)
# together. Press Ctrl+C once to stop both cleanly.
#
#   ./start.sh
#
set -euo pipefail

BACKEND_PORT=8000
FRONTEND_PORT=5173

# Always run relative to this script's own location, no matter where it's called from.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"

green() { printf "\033[0;32m%s\033[0m\n" "$1"; }
yellow() { printf "\033[0;33m%s\033[0m\n" "$1"; }
red() { printf "\033[0;31m%s\033[0m\n" "$1"; }

# --- free a port if a stale server is squatting on it ---------------------
free_port() {
  local port="$1" name="$2"
  local pid
  pid="$(lsof -tnP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null | head -1 || true)"
  if [ -n "$pid" ]; then
    yellow "Port $port ($name) is busy — stopping the old process (pid $pid)…"
    kill "$pid" 2>/dev/null || true
    sleep 1
  fi
}

free_port "$BACKEND_PORT" backend
free_port "$FRONTEND_PORT" frontend

# --- start backend --------------------------------------------------------
green "Starting backend  → http://localhost:$BACKEND_PORT"
(
  cd "$BACKEND"
  exec uv run uvicorn app.main:app --reload --port "$BACKEND_PORT"
) &
BACKEND_PID=$!

# --- start frontend -------------------------------------------------------
green "Starting frontend → http://localhost:$FRONTEND_PORT"
(
  cd "$FRONTEND"
  exec npm run dev
) &
FRONTEND_PID=$!

# --- stop both together on Ctrl+C -----------------------------------------
cleanup() {
  echo
  yellow "Shutting down…"
  kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
  wait "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
  green "Both servers stopped."
}
trap cleanup INT TERM

green ""
green "NimbusSupport is starting up."
green "  Open  →  http://localhost:$FRONTEND_PORT"
green "  Stop  →  press Ctrl+C in this window"
green ""

# Poll: if either server exits on its own, tear the other down too.
# (A plain loop instead of `wait -n`, which macOS's bash 3.2 doesn't have.)
while kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null; do
  sleep 1
done
red "One server stopped unexpectedly — shutting the other down too."
cleanup
