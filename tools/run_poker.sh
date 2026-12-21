#!/bin/bash
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

SERIAL="${ANDROID_SERIAL:-emulator-5554}"
SDK="${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}"
ADB="${ADB:-$SDK/platform-tools/adb}"
EMULATOR="${EMULATOR:-$SDK/emulator/emulator}"
AVD="${ANDROID_AVD:-Pixel_8}"
CALL_BUDGET="${CALL_BUDGET:-100000}"
RAISE_BUDGET="${RAISE_BUDGET:-100000}"
STOP=0
ATTEMPT=0

if [[ ! -x "$ADB" ]]; then
  echo "ADB not found: $ADB" >&2
  exit 1
fi

stop_runner() {
  STOP=1
  echo "Stopping supervisor after current process exits..."
}
trap stop_runner INT TERM

ensure_device() {
  if ! "$ADB" devices | awk -v serial="$SERIAL" '$1 == serial && $2 == "device" { found=1 } END { exit !found }'; then
    if ! pgrep -f "emulator.*-avd $AVD" >/dev/null 2>&1; then
      if [[ ! -x "$EMULATOR" ]]; then
        echo "Android emulator not found: $EMULATOR" >&2
        return 1
      fi
      echo "Starting AVD $AVD for $SERIAL..."
      nohup "$EMULATOR" -avd "$AVD" -no-snapshot-save \
        </dev/null >/tmp/autopoker-emulator.log 2>&1 &
    else
      echo "AVD $AVD is already running; reconnecting to $SERIAL..."
    fi
  fi

  echo "Waiting for $SERIAL..."
  local deadline=$((SECONDS + 240))
  until "$ADB" devices | awk -v serial="$SERIAL" '$1 == serial && $2 == "device" { found=1 } END { exit !found }'; do
    if (( SECONDS >= deadline )); then
      echo "Timed out waiting for $SERIAL." >&2
      return 1
    fi
    sleep 2
  done

  deadline=$((SECONDS + 240))
  until [[ "$("$ADB" -s "$SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == "1" ]]; do
    if (( SECONDS >= deadline )); then
      echo "Android boot timed out." >&2
      return 1
    fi
    sleep 2
  done
  sleep 3
}

while (( STOP == 0 )); do
  ATTEMPT=$((ATTEMPT + 1))
  if ! ensure_device; then
    echo "Device startup failed; retrying in 20s..."
    sleep 20
    continue
  fi

  if [[ -n "${LOG_FILE:-}" ]]; then
    if (( ATTEMPT == 1 )); then
      CURRENT_LOG="$LOG_FILE"
    else
      CURRENT_LOG="${LOG_FILE%.jsonl}-retry-$ATTEMPT.jsonl"
    fi
  else
    CURRENT_LOG="runs/pilot-$(date +%Y%m%d-%H%M%S)-$ATTEMPT.jsonl"
  fi
  mkdir -p "$(dirname "$CURRENT_LOG")"

  echo "Starting Poker Online supervisor attempt $ATTEMPT (log: $CURRENT_LOG)"
  .venv/bin/python tools/run_tcp.py --live --serial "$SERIAL" --launch --execute \
    --forever --call-budget "$CALL_BUDGET" --raise-budget "$RAISE_BUDGET" \
    --log "$CURRENT_LOG" "$@"
  STATUS=$?

  if (( STOP != 0 )); then
    break
  fi

  echo "Pilot exited (status $STATUS). Closing Poker Online before recovery..."
  # Fully stop only the poker app; keep the same Pixel_8 emulator alive.
  # This clears stale table/lobby state before the next launcher attempt.
  if "$ADB" -s "$SERIAL" shell am force-stop com.rstgames.poker; then
    echo "Poker Online force-stopped."
  else
    echo "Warning: could not force-stop Poker Online; will retry after recovery delay." >&2
  fi

  # Verify the app process is no longer present when Android reports it.
  for _ in {1..10}; do
    if ! "$ADB" -s "$SERIAL" shell pidof com.rstgames.poker 2>/dev/null | tr -d '\r' | grep -q '[0-9]'; then
      break
    fi
    sleep 1
  done

  if (( STOP != 0 )); then
    break
  fi
  echo "Waiting 20 seconds before reopening Poker Online..."
  sleep 20
done

echo "Poker supervisor stopped."
