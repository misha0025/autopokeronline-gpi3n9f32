#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

LOG_FILE="${LOG_FILE:-runs/pilot-$(date +%s).jsonl}"
SERIAL="${ANDROID_SERIAL:-emulator-5554}"
RUN_SECONDS="${RUN_SECONDS:-950}"
MAX_ACTIONS="${MAX_ACTIONS:-200}"
CALL_BUDGET="${CALL_BUDGET:-100000}"
RAISE_BUDGET="${RAISE_BUDGET:-100000}"

exec .venv/bin/python tools/run_tcp.py \
  --live --serial "$SERIAL" --launch --execute \
  --seconds "$RUN_SECONDS" --max-actions "$MAX_ACTIONS" \
  --call-budget "$CALL_BUDGET" --raise-budget "$RAISE_BUDGET" \
  --log "$LOG_FILE" "$@"
