#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from poker_engine.reader import read_frame

parser = argparse.ArgumentParser(description="Inspect a saved frame without touching the game")
parser.add_argument("image", type=Path)
args = parser.parse_args()
try:
    with Image.open(args.image) as image:
        print(json.dumps(read_frame(image.convert("RGB")), indent=2))
except ValueError as exc:
    print(json.dumps({"rejected": str(exc)}))
    sys.exit(1)
