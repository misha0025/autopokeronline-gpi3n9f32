"""Calibrated raise-panel handling. No default coordinates are assumed."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
from .reader import ocr_crop, number


@dataclass(frozen=True)
class PanelProfile:
    # Coordinates are normalized to the application's 360x800 portrait frame.
    slider_start: tuple
    slider_end: tuple
    amount_box: tuple
    confirm: tuple
    cancel: tuple
    marker_box: tuple
    marker_text: str

    def __post_init__(self):
        for point in (self.slider_start, self.slider_end, self.confirm, self.cancel):
            if len(point) != 2 or not (0 <= point[0] < 360 and 0 <= point[1] < 800):
                raise ValueError("Invalid panel point")
        for box in (self.amount_box, self.marker_box):
            if len(box) != 4 or not (0 <= box[0] < box[2] <= 360 and 0 <= box[1] < box[3] <= 800):
                raise ValueError("Invalid panel crop")
        if not self.marker_text or self.slider_start[0] >= self.slider_end[0]:
            raise ValueError("Invalid panel profile")

    @classmethod
    def load(cls, path):
        return cls(**json.loads(Path(path).read_text()))


def read_panel(image, profile):
    if image.size != (360, 800):
        raise ValueError("Unsupported resolution")
    marker = [r["text"] for r in ocr_crop(image, profile.marker_box, 4)
              if r["confidence"] >= .9]
    if profile.marker_text not in marker:
        raise ValueError("Raise panel marker missing")
    amounts = [number(r["text"]) for r in ocr_crop(image, profile.amount_box, 4)
               if r["confidence"] >= .95 and re.fullmatch(r"\d+(?:[.,]\d{1,2})?", r["text"])]
    if len(amounts) != 1:
        raise ValueError("Uncertain raise amount")
    return amounts[0]


def set_and_confirm(profile, target, minimum, maximum, budget, screenshot, tap, read=read_panel):
    """Adjust a calibrated slider and confirm only an exactly verified legal amount.

    All amounts are integer hundredths of a chip. The caller must supply verified
    legal bounds and budget. A nonlinear slider is handled by bounded bisection.
    """
    if not 0 < minimum <= target <= maximum or target > budget:
        raise ValueError("Raise outside legal bounds or budget")
    current = read(screenshot(), profile)
    left, right = profile.slider_start[0], profile.slider_end[0]
    y = profile.slider_start[1]
    if profile.slider_end[1] != y:
        raise ValueError("Slider must be horizontal")
    for _ in range(12):
        if current == target:
            # Re-read immediately before confirming.
            if read(screenshot(), profile) != target:
                raise ValueError("Raise amount changed")
            tap(*profile.confirm)
            return
        x = (left + right) // 2
        if left > right:
            break
        tap(x, y)
        current = read(screenshot(), profile)
        if current < target:
            left = x + 1
        elif current > target:
            right = x - 1
    raise ValueError("Could not set exact raise amount")


@dataclass(frozen=True)
class ExecutionProfile:
    panel: PanelProfile
    open_point: tuple
    minimum_box: tuple
    maximum_box: tuple
    hero_bet_box: tuple

    def __post_init__(self):
        if len(self.open_point) != 2 or not (0 <= self.open_point[0] < 360 and 0 <= self.open_point[1] < 800):
            raise ValueError("Invalid open point")
        for b in (self.minimum_box, self.maximum_box, self.hero_bet_box):
            if len(b) != 4 or not (0 <= b[0] < b[2] <= 360 and 0 <= b[1] < b[3] <= 800):
                raise ValueError("Invalid bounds crop")

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text())
        data["panel"] = PanelProfile(**data["panel"])
        return cls(**data)


def read_amount_box(image, box):
    values = [number(r["text"]) for r in ocr_crop(image, box, 4)
              if r["confidence"] >= .95 and re.fullmatch(r"\d+(?:[.,]\d{1,2})?", r["text"])]
    if len(values) != 1:
        raise ValueError("Uncertain panel bounds")
    return values[0]


def panel_bounds(image, profile, read=read_panel, amount=read_amount_box):
    read(image, profile.panel)  # Verify the dialog marker first.
    low = amount(image, profile.minimum_box)
    high = amount(image, profile.maximum_box)
    bet = amount(image, profile.hero_bet_box)
    if not 0 <= bet < low <= high:
        raise ValueError("Invalid panel bounds")
    return low, high, bet
