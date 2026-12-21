"""Inspect a saved history-panel screenshot without interacting with the game."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from poker_engine.history import read_history, HistoryModels

p = argparse.ArgumentParser()
p.add_argument("image", type=Path)
p.add_argument("--box", type=int, nargs=4, default=(50, 243, 360, 600),
               help="History text crop in a 360x800 frame")
a = p.parse_args()
with Image.open(a.image) as raw:
    image = raw.convert("RGB")
    if image.size != (360, 800):
        p.error("Expected a 360x800 frame")
    events = read_history(image, tuple(a.box))
models = HistoryModels()
valid = models.update(events)
print(json.dumps({"events": [asdict(e) for e in events], "history_valid": valid,
                  "street": models.street,
                  "ranges": {name: m.range_fraction(models.street)
                             for name, m in models.models.items()} if valid else {}},
                 ensure_ascii=False, indent=2))
