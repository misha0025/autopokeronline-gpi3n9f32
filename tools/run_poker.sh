#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.." || exit 1

SERIAL="${ANDROID_SERIAL:-emulator-5554}"
SDK="${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}"
ADB="${ADB:-$SDK/platform-tools/adb}"
EMULATOR="${EMULATOR:-$SDK/emulator/emulator}"
AVD="${ANDROID_AVD:-Pixel_8}"

if [[ ! -x "$ADB" ]]; then
  echo "ADB not found: $ADB" >&2
  exit 1
fi

# Start the configured AVD if it is not already registered with ADB.
if ! "$ADB" devices | awk -v serial="$SERIAL" '$1 == serial { found=1 } END { exit !found }'; then
  if pgrep -f "emulator.*-avd $AVD" >/dev/null 2>&1; then
    echo "Emulator process exists; waiting for ADB..."
  else
    if [[ ! -x "$EMULATOR" ]]; then
      echo "Android emulator not found: $EMULATOR" >&2
      exit 1
    fi
    echo "Starting Android emulator $AVD ($SERIAL)..."
    nohup "$EMULATOR" -avd "$AVD" -no-snapshot-save \
      </dev/null >/tmp/autopoker-emulator.log 2>&1 &
  fi
fi

echo "Waiting for Android device $SERIAL..."
"$ADB" -s "$SERIAL" wait-for-device
deadline=$((SECONDS + 240))
until [[ "$("$ADB" -s "$SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == "1" ]]; do
  if (( SECONDS >= deadline )); then
    echo "Android boot timed out." >&2
    exit 1
  fi
  sleep 2
done
sleep 5

LOG_FILE="${LOG_FILE:-runs/pilot-$(date +%Y%m%d-%H%M%S).jsonl}"
CALL_BUDGET="${CALL_BUDGET:-100000}"
RAISE_BUDGET="${RAISE_BUDGET:-100000}"
exec .venv/bin/python tools/run_tcp.py --live --serial "$SERIAL" --launch --execute --forever --call-budget "$CALL_BUDGET" --raise-budget "$RAISE_BUDGET" --log "$LOG_FILE" "$@"
