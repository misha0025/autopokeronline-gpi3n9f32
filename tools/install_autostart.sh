#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.misha.autopokeronline"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"

ROOT="$ROOT" PLIST="$PLIST" LABEL="$LABEL" python3 - <<'PY'
import os
import plistlib

root = os.environ["ROOT"]
path = os.environ["PLIST"]
label = os.environ["LABEL"]
job = {
    "Label": label,
    "ProgramArguments": ["/bin/bash", os.path.join(root, "tools", "autostart_poker.sh")],
    "WorkingDirectory": root,
    "RunAtLoad": True,
    "StandardOutPath": os.path.expanduser("~/Library/Logs/autopokeronline.log"),
    "StandardErrorPath": os.path.expanduser("~/Library/Logs/autopokeronline-error.log"),
    "EnvironmentVariables": {
        "HOME": os.path.expanduser("~"),
        "ANDROID_SERIAL": "emulator-5554",
    },
}
with open(path, "wb") as stream:
    plistlib.dump(job, stream)
PY

UID_NOW="$(id -u)"
launchctl bootout "gui/$UID_NOW/$LABEL" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$UID_NOW" "$PLIST"
launchctl enable "gui/$UID_NOW/$LABEL"
echo "Installed $PLIST"
echo "The emulator and poker pilot will start automatically after you log in."
