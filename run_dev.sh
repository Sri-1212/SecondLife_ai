#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -x "$ROOT_DIR/backend/.venv/bin/python" ]; then
  PY_CMD="$ROOT_DIR/backend/.venv/bin/python"
else
  PY_CMD="python3"
fi

cleanup() {
  echo ""
  echo "Stopping SecondLife AI servers..."
  kill "${BACK_PID:-}" "${FRONT_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Starting backend on http://localhost:8000 ..."
(
  cd "$ROOT_DIR/backend"
  "$PY_CMD" -m uvicorn app.main:app --reload --port 8000
) &
BACK_PID=$!

echo "Starting frontend on http://localhost:5173 ..."
(
  cd "$ROOT_DIR/frontend"
  npm run dev
) &
FRONT_PID=$!

echo "Backend API:  http://localhost:8000/docs"
echo "Frontend App: http://localhost:5173"
echo "Press Ctrl+C to stop both servers."

wait "$BACK_PID" "$FRONT_PID"
