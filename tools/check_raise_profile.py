"""Read-only validation of a calibrated raise dialog screenshot."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from poker_engine.raise_panel import ExecutionProfile, panel_bounds, read_panel

p = argparse.ArgumentParser()
p.add_argument("profile", type=Path)
p.add_argument("screenshot", type=Path)
a = p.parse_args()
try:
    profile = ExecutionProfile.load(a.profile)
    with Image.open(a.screenshot) as raw:
        image = raw.convert("RGB")
        low, high, bet = panel_bounds(image, profile)
        print(json.dumps({"minimum_cents": low, "maximum_cents": high,
                          "hero_bet_cents": bet, "amount_cents": read_panel(image, profile.panel)}, indent=2))
except (ValueError, KeyError, TypeError, OSError) as exc:
    p.error(str(exc))
