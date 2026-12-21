"""Add a manually verified card crop to the local calibration set."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from poker_engine.vision import BOARD, HERO, TEMPLATES, features

p = argparse.ArgumentParser()
p.add_argument("image", type=Path)
p.add_argument("card", help="e.g. As or Tc")
p.add_argument("slot", choices=["b0","b1","b2","b3","b4","h0","h1"])
a = p.parse_args()
if len(a.card) != 2 or a.card[0] not in "23456789TJQKA" or a.card[1] not in "cdhs":
    p.error("Invalid card")
box = (BOARD if a.slot[0] == "b" else HERO)[int(a.slot[1])]
with Image.open(a.image) as image:
    if image.size != (360, 800):
        p.error("Expected 360x800")
    crop = image.crop(box)
    _, suit = features(crop)
    if suit != a.card[1]:
        p.error(f"Color indicates suit {suit}; inspect the image")
    TEMPLATES.mkdir(exist_ok=True)
    index = 0
    while (path := TEMPLATES / f"{a.card[0]}_{a.card[1]}_{index}.png").exists():
        index += 1
    crop.save(path)
    print(path)
