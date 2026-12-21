#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SERIAL="${ANDROID_SERIAL:-emulator-5554}"
SDK="${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}"
ADB="${ADB:-$SDK/platform-tools/adb}"
EMULATOR="${EMULATOR:-$SDK/emulator/emulator}"
AVD="${ANDROID_AVD:-Pixel_8}"

if [[ ! -x "$ADB" ]]; then
  echo "ADB not found: $ADB" >&2
  exit 1
fi

if ! "$ADB" devices | awk -v serial="$SERIAL" '$1 == serial && $2 == "device" { found=1 } END { exit !found }'; then
  if [[ ! -x "$EMULATOR" ]]; then
    echo "Android emulator not found: $EMULATOR" >&2
    exit 1
  fi
  echo "Starting Android emulator $AVD ($SERIAL)..."
  nohup "$EMULATOR" -avd "$AVD" -no-snapshot-save \
    </dev/null >/tmp/autopoker-emulator.log 2>&1 &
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

# Let Android finish rendering its home screen before the live pilot reconnects.
sleep 5
cd "$ROOT"
exec bash tools/run_poker.sh
