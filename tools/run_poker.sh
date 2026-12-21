#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

LOG_FILE="${LOG_FILE:-runs/pilot-$(date +%Y%m%d-%H%M%S).jsonl}"
SERIAL="${ANDROID_SERIAL:-emulator-5554}"
CALL_BUDGET="${CALL_BUDGET:-100000}"
RAISE_BUDGET="${RAISE_BUDGET:-100000}"

exec .venv/bin/python tools/run_tcp.py \
  --live --serial "$SERIAL" --launch --execute --forever \
  --call-budget "$CALL_BUDGET" --raise-budget "$RAISE_BUDGET" \
  --log "$LOG_FILE" "$@"
