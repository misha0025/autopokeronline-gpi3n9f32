"""Read-only observation of the Android screen. Never sends input events."""
import argparse
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from poker_engine.reader import read_frame
from poker_engine.strategy_v2 import decide

p = argparse.ArgumentParser()
p.add_argument("--serial", default=None)
p.add_argument("--opponents", type=int, required=True, choices=range(1, 5),
               help="Manually supplied active opponent count")
p.add_argument("--seconds", type=int, default=30)
p.add_argument("--log", type=Path, default=Path("runs/observations.jsonl"))
a = p.parse_args()
adb = shutil.which("adb") or str(Path.home() / "Library/Android/sdk/platform-tools/adb")
cmd = [adb] + (["-s", a.serial] if a.serial else []) + ["exec-out", "screencap", "-p"]
a.log.parent.mkdir(parents=True, exist_ok=True)
end = time.monotonic() + a.seconds
previous = None
with a.log.open("a") as log:
    while time.monotonic() < end:
        try:
            frame = Image.open(io.BytesIO(subprocess.check_output(cmd, timeout=10))).convert("RGB")
            state = read_frame(frame)
            key = json.dumps(state, sort_keys=True)
            if key == previous:
                suggestion = decide(state["hero"], state["board"], a.opponents,
                                    state["pot_cents"], state["call_cents"], None, None,
                                    trials=100, players=a.opponents + 1)
                row = {"time": time.time(), "state": state,
                       "suggestion": suggestion.action, "mode": "read_only"}
                log.write(json.dumps(row) + "\n")
                log.flush()
            previous = key
        except (ValueError, subprocess.SubprocessError, OSError):
            previous = None
        time.sleep(1)
print(f"Read-only observation saved to {a.log}")
