"""Conservative card reader for saved Pixel 8 frames. Unknown cards are rejected."""
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "card_templates"
BOARD = [(1 + 72*i, 298, 70 + 72*i, 394) for i in range(5)]
HERO = [(138, 654, 178, 710), (182, 654, 223, 710)]


def features(card):
    im = card.convert("RGB")
    w, h = im.size
    # Keep the rank glyph above the suit and away from the face-card artwork.
    crop = im.crop((round(w*.08), round(h*.05), round(w*.53), round(h*.41)))
    pixels = crop.load()
    mask = Image.new("L", crop.size)
    out = mask.load()
    colors = []
    for y in range(crop.height):
        for x in range(crop.width):
            r,g,b = pixels[x,y]
            ink = min(r,g,b) < 175 and max(r,g,b) - min(r,g,b) > 25 or max(r,g,b) < 110
            if ink:
                out[x,y] = 255
                colors.append((r,g,b))
    box = mask.getbbox()
    if not box or len(colors) < 5:
        raise ValueError("No readable rank")
    mask = mask.crop(box).resize((32, 32), Image.Resampling.BILINEAR)
    rgb = tuple(sum(c[i] for c in colors)/len(colors) for i in range(3))
    r,g,b = rgb
    suit = "s" if max(rgb) < 115 else "c" if g > r*1.25 and g > b*.85 else "h" if r > g*1.3 and r > b*1.2 else "d" if b > r*1.3 else None
    if suit is None:
        raise ValueError("Unknown suit color")
    return mask, suit


def is_card(card):
    im = card.convert("RGB")
    return sum(min(p) > 220 for p in im.get_flattened_data()) / (im.width * im.height) > .25


@lru_cache(maxsize=256)
def _template_mask(path, modified_ns):
    with Image.open(path) as sample:
        mask, _ = features(sample)
        return mask


def identify(card, max_distance=52, min_gap=5):
    mask, suit = features(card)
    scores = {}
    for path in TEMPLATES.glob("*.png"):
        ref = _template_mask(path, path.stat().st_mtime_ns)
        distance = ImageStat.Stat(ImageChops.difference(mask, ref)).mean[0]
        rank = path.name.split("_")[0]
        scores[rank] = min(scores.get(rank, float("inf")), distance)
    ordered = sorted(scores.items(), key=lambda p: p[1])
    if len(ordered) < 2 or ordered[0][1] > max_distance or ordered[1][1] - ordered[0][1] < min_gap:
        raise ValueError("Uncertain rank")
    return ordered[0][0] + suit


def read_cards(image):
    if image.size != (360, 800):
        raise ValueError("Expected 360x800 frame")
    hero = [image.crop(b) for b in HERO]
    if not all(is_card(c) for c in hero):
        raise ValueError("Hero cards not visible")
    board = [image.crop(b) for b in BOARD]
    visible = [c for c in board if is_card(c)]
    if len(visible) not in (0, 3, 4, 5):
        raise ValueError("Incomplete board")
    cards = [identify(c) for c in hero + visible]
    if len(set(cards)) != len(cards):
        raise ValueError("Duplicate recognized card")
    return cards[:2], cards[2:]
