"""Replay a numbered screenshot sequence without sending input to Android."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from poker_engine.boundaries import BoundaryMonitor
from poker_engine.reader import boundary_observation
from poker_engine.tracker import HandTracker

p = argparse.ArgumentParser()
p.add_argument("frames", type=Path, help="Directory containing frame-N.png")
p.add_argument("--output", type=Path, required=True, help="New tracker directory")
p.add_argument("--hero-name", required=True)
p.add_argument("--big-blind-cents", type=int, required=True)
timing = p.add_mutually_exclusive_group()
timing.add_argument("--interval", type=float, default=1, help="Assumed seconds between frames")
timing.add_argument("--timestamped", action="store_true", help="Use nanoseconds in trace filenames")
a = p.parse_args()
if a.interval <= 0 or a.output.exists():
    p.error("Use a positive interval and a new output directory")
paths = sorted((x for x in a.frames.glob("frame-*.png") if re.fullmatch(r"frame-\d+\.png", x.name)),
               key=lambda x: int(x.stem.split("-")[1]))
if not paths:
    p.error("No numbered frames")
tracker = HandTracker(a.output)
monitor = BoundaryMonitor(tracker, a.big_blind_cents)
counts = Counter()
for i, path in enumerate(paths):
    with Image.open(path) as raw:
        obs = boundary_observation(raw.convert("RGB"), a.hero_name)
    counts[obs.kind] += 1
    if a.timestamped:
        now = (int(path.stem.split("-")[1]) - int(paths[0].stem.split("-")[1])) / 1e9
    else:
        now = i * a.interval
    result = monitor.observe(obs, now)
    if result:
        counts["settled"] += 1
print(json.dumps({"observations": counts, "open_hand": tracker.current() is not None}, indent=2))
