#!/usr/bin/env bash
# Start/stop the U1 filament model finder.
#   ./run.sh start   -> start in background, print URL
#   ./run.sh stop    -> stop the background server
#   ./run.sh status  -> show status
#   ./run.sh fg      -> run in foreground (Ctrl+C to stop)
set -euo pipefail

cd "$(dirname "$0")"

PORT="${PORT:-8765}"
HOST="${HOST:-127.0.0.1}"
PID_FILE="data/uvicorn.pid"
LOG_FILE="data/uvicorn.log"
mkdir -p data

export GIT_SHA="${GIT_SHA:-$(git rev-parse HEAD 2>/dev/null || echo dev)}"

is_running() {
  [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
}

case "${1:-start}" in
  start)
    if is_running; then
      echo "already running (pid $(cat "$PID_FILE")) -> http://$HOST:$PORT"
      exit 0
    fi
    nohup python3 -m uvicorn app.main:app --host "$HOST" --port "$PORT" > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    sleep 2
    if is_running; then
      echo "started (pid $(cat "$PID_FILE"), sha $GIT_SHA) -> http://$HOST:$PORT"
      echo "log: $LOG_FILE"
    else
      echo "failed to start; last log lines:" >&2
      tail -20 "$LOG_FILE" >&2
      exit 1
    fi
    ;;
  stop)
    if is_running; then
      kill "$(cat "$PID_FILE")" && rm -f "$PID_FILE"
      echo "stopped"
    else
      echo "not running"
    fi
    ;;
  status)
    if is_running; then
      echo "running (pid $(cat "$PID_FILE")) -> http://$HOST:$PORT"
      curl -s "http://$HOST:$PORT/api/version" || true
      echo
    else
      echo "not running"
    fi
    ;;
  fg)
    exec python3 -m uvicorn app.main:app --host "$HOST" --port "$PORT"
    ;;
  *)
    echo "usage: $0 {start|stop|status|fg}" >&2
    exit 2
    ;;
esac
