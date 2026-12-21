"""Visual checks for the lobby and spectator seat state."""
from pathlib import Path
import re
from PIL import Image, ImageChops, ImageStat
from .reader import ocr_crop

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SEATS = [(0, 59, 61, 114), (299, 59, 360, 114),
         (0, 565, 61, 620), (299, 565, 360, 620)]


def match(image, box, name, tolerance=8):
    with Image.open(ASSETS / (name + ".png")) as ref:
        delta = ImageChops.difference(image.crop(box).convert("RGB"), ref.convert("RGB"))
    return sum(ImageStat.Stat(delta).mean) / 3 <= tolerance


def spectator(image):
    return match(image, (70, 679, 290, 709), "spectator", 7)


def empty_seat(image):
    for i, box in enumerate(SEATS):
        if match(image, box, f"empty_seat_{i}", 9):
            return ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
    return None


def opened(image):
    return match(image, (105, 8, 255, 42), "opened_title", 4)


def candidate_rows(image):
    """Return visible low-stakes, non-full Holdem rows, in screen order."""
    rows = []
    for i in range(6):
        y = 160 + 78 * i
        if y + 78 > 704:
            break
        if not match(image, (124, y + 44, 194, y + 68), "lobby_icons", 15):
            continue
        words = [r["text"] for r in ocr_crop(image, (0, y, 360, y + 78), 2)
                 if r["confidence"] >= .85]
        buyin = any(re.fullmatch(r"20\s*[-–]\s*200", w) for w in words)
        seats = any(re.fullmatch(r"[1-4]/5", w.replace(" ", "")) for w in words)
        blinds = any(w.lower().startswith("blinds") and
                     re.sub(r"\D", "", w) == "0501" for w in words)
        if buyin and seats and blinds:
            rows.append((330, y + 53))
    return rows
