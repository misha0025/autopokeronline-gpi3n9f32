"""Read-only interpretation of saved Pixel 8 frames."""
from functools import lru_cache
import json
from pathlib import Path
import re
import subprocess
import tempfile
from PIL import Image, ImageChops, ImageOps
from .vision import read_cards

ROOT = Path(__file__).resolve().parent.parent
AMOUNT = r"\d+(?:[.,]\d{1,2})?"
HERO_BET_BOX = (151, 559, 211, 580)


def ocr_crop(image, box, scale=3):
    crop = image.crop(box).convert("RGB")
    return json.loads(_ocr_pixels(crop.size, crop.tobytes(), scale))


@lru_cache(maxsize=128)
def _ocr_pixels(size, pixels, scale):
    # Identical crops can share OCR even when the turn timer animates elsewhere.
    crop = Image.frombytes("RGB", size, pixels)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "crop.png"
        crop.resize((crop.width * scale, crop.height * scale)).save(path)
        result = subprocess.run([str(ROOT / "tools/vision"), str(path)],
                                check=True, capture_output=True, text=True)
        return result.stdout


def number(text):
    if not re.fullmatch(AMOUNT, text):
        raise ValueError("Invalid amount")
    return round(float(text.replace(",", ".")) * 100)


def read_blinds(image):
    """Read the small and big blinds from the table header in hundredths."""
    rows = ocr_crop(image, (125, 0, 220, 30), 4)
    amounts = [
        re.fullmatch(r"(\d+(?:[.,]\d{1,2})?)\s*/\s*(\d+(?:[.,]\d{1,2})?)", row["text"])
        for row in rows if row["confidence"] >= .95
    ]
    matches = [amount for amount in amounts if amount]
    if len(matches) != 1:
        raise ValueError("Uncertain table blinds")
    return tuple(number(amount) for amount in matches[0].groups())


def read_hero_stack(image):
    """Read the visible stack, which may exclude chips already bet this hand."""
    if image.size != (360, 800):
        raise ValueError("Unsupported resolution")
    amounts = []
    for scale in (4, 6):
        rows = ocr_crop(image, (165, 583, 205, 596), scale)
        values = [number(r["text"]) for r in rows if r["confidence"] >= .95
                  and re.fullmatch(AMOUNT, r["text"])]
        if len(values) != 1:
            raise ValueError("Uncertain hero stack")
        amounts.append(values[0])
    if amounts[0] != amounts[1]:
        raise ValueError("Uncertain hero stack")
    return amounts[0]


def read_red_call_amount(image):
    """Isolate the red amount beneath a verified Call label."""
    red, green, blue = image.crop((143, 758, 217, 777)).convert("RGB").split()
    mask = ImageChops.subtract(red, ImageChops.lighter(green, blue))
    mask = mask.point(lambda value: 255 if value > 35 else 0)
    box = mask.getbbox()
    if box is None:
        raise ValueError("Uncertain call amount")
    crop = ImageOps.expand(ImageOps.invert(mask.crop(box)), border=4, fill="white")
    amounts = [row["text"] for row in ocr_crop(crop, (0, 0, *crop.size), 8)
               if row["confidence"] >= .95 and re.fullmatch(AMOUNT, row["text"])]
    if len(amounts) != 1 or number(amounts[0]) <= 0:
        raise ValueError("Uncertain call amount")
    return number(amounts[0])


def read_hero_bet(image):
    """Read chips the hero has already committed on this street."""
    area = image.crop(HERO_BET_BOX).convert("RGB")
    if not any(min(pixel) > 200 for pixel in area.get_flattened_data()):
        return 0
    amounts = [number(row["text"]) for row in ocr_crop(image, HERO_BET_BOX, 5)
               if row["confidence"] >= .95 and re.fullmatch(AMOUNT, row["text"])]
    if len(amounts) != 1:
        raise ValueError("Uncertain hero bet")
    return amounts[0]


def read_frame(image):
    if image.size != (360, 800):
        raise ValueError("Unsupported resolution")
    hero, board = read_cards(image)
    pot_rows = ocr_crop(image, (135, 258, 225, 294))
    pots = [re.fullmatch(r"Pot:\s*(\d+(?:[.,]\d{1,2})?)", r["text"], re.I)
            for r in pot_rows if r["confidence"] >= .85]
    pots = [p for p in pots if p]
    if len(pots) != 1:
        raise ValueError("Uncertain pot")
    buttons = ocr_crop(image, (0, 709, 360, 778))
    buttons = [r for r in buttons if r["confidence"] >= .85]
    labels = {r["text"] for r in buttons}
    if "Call Any" in labels or "Fold" not in labels:
        raise ValueError("Not a verified call decision screen")
    if "Check" in labels and ("Raise" in labels or "Bet" in labels) and "Call" not in labels:
        return {"hero": hero, "board": board, "pot_cents": number(pots[0].group(1)),
                "call_cents": 0, "raise_visible": True}
    if "Call" not in labels:
        raise ValueError("Not a verified call decision screen")
    # Call amount is printed under the center button.
    amounts = [r["text"] for r in buttons
               if .43 < r.get("x", 0) < .57 and r.get("y", 0) > .72
               and re.fullmatch(AMOUNT, r["text"])]
    if len(amounts) > 1:
        raise ValueError("Uncertain call amount")
    call_to = number(amounts[0]) if amounts else read_red_call_amount(image)
    call = call_to - read_hero_bet(image)
    if call <= 0:
        raise ValueError("Invalid call after hero bet")
    return {"hero": hero, "board": board, "pot_cents": number(pots[0].group(1)),
            "call_cents": call, "call_to_cents": call_to,
            "raise_visible": bool({"Raise", "Bet"} & labels)}


def boundary_observation(image, hero_name):
    """Classify only strongly recognized idle or active screens."""
    from .boundaries import Observation
    from .lobby import match
    from .vision import HERO, is_card, identify
    if image.size != (360, 800):
        return Observation("unknown")
    if not match(image, (145, 29, 215, 81), "table_deck", 5):
        return Observation("unknown")
    try:
        if (match(image, (135, 258, 225, 294), "idle_pot", 3)
                and match(image, (0, 298, 360, 394), "idle_board", 3)
                and not any(is_card(image.crop(b)) for b in HERO)):
            names = [r["text"].strip().casefold() for r in ocr_crop(image, (150, 643, 210, 656), 4)
                     if r["confidence"] >= .9]
            if names == [hero_name.strip().casefold()]:
                return Observation("idle", read_hero_stack(image))
        if all(is_card(image.crop(b)) for b in HERO):
            pots = [r for r in ocr_crop(image, (135, 258, 225, 294))
                    if r["confidence"] >= .9 and re.fullmatch(r"Pot:\s*\d+(?:[.,]\d{1,2})?", r["text"], re.I)]
            cards = tuple(identify(image.crop(b)) for b in HERO)
            if len(set(cards)) == 2:
                return Observation("active" if len(pots) == 1 else "retained", cards=cards)
    except ValueError:
        pass
    return Observation("unknown")
