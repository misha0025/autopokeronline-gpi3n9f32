"""Report rejection reasons for a folder of recorded screenshots."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from poker_engine.reader import read_frame
from poker_engine.seats import active_opponents

p = argparse.ArgumentParser()
p.add_argument("directory", type=Path)
p.add_argument("--output", type=Path)
a = p.parse_args()
counts = Counter()
for path in sorted(a.directory.glob("frame-*.png")):
    try:
        with Image.open(path) as raw:
            image = raw.convert("RGB")
            read_frame(image)
            opponents = active_opponents(image)
            counts[f"accepted_{opponents}_opponents"] += 1
    except (ValueError, OSError) as exc:
        counts[str(exc)] += 1
report = json.dumps(dict(counts), ensure_ascii=False, indent=2)
print(report)
if a.output:
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(report + "\n", encoding="utf-8")
