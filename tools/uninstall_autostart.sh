#!/bin/bash
set -euo pipefail
LABEL="com.misha.autopokeronline"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
UID_NOW="$(id -u)"
launchctl bootout "gui/$UID_NOW/$LABEL" >/dev/null 2>&1 || true
rm -f "$PLIST"
echo "Removed Poker Online auto-start."
