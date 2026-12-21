"""Create a contact sheet of distinct candidate card crops for manual calibration."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image, ImageDraw, ImageChops, ImageStat
from poker_engine.vision import BOARD, HERO, is_card, features
p = argparse.ArgumentParser()
p.add_argument("directory", type=Path)
a = p.parse_args()
groups = []
for path in sorted(a.directory.glob("frame-*.png")):
    with Image.open(path) as raw:
        im = raw.convert("RGB")
    if im.size != (360, 800):
        continue
    for slot, box in [(f"b{i}", b) for i, b in enumerate(BOARD)] + [(f"h{i}", b) for i, b in enumerate(HERO)]:
        crop = im.crop(box)
        if not is_card(crop):
            continue
        try:
            mask, suit = features(crop)
        except ValueError:
            continue
        if any(suit == s and ImageStat.Stat(ImageChops.difference(mask, m)).mean[0] < 20
               for _, _, m, s in groups):
            continue
        groups.append((path, slot, mask, suit))
out = Image.new("RGB", (800, max(1, (len(groups) + 9) // 10) * 100), "white")
draw = ImageDraw.Draw(out)
for i, (path, slot, _, _) in enumerate(groups):
    box = (BOARD if slot[0] == "b" else HERO)[int(slot[1])]
    with Image.open(path) as im:
        crop = im.crop(box).resize((48, 70))
    x, y = i % 10 * 80, i // 10 * 100
    out.paste(crop, (x, y))
    draw.text((x, y + 71), path.stem[6:] + " " + slot, fill="black")
out.save(a.directory / "cards-sheet.png")
print(len(groups), "candidates")
