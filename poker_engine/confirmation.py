"""Verify visible acknowledgements for the supported quick actions."""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops

from .reader import read_hero_stack

MARK_BOX = (153, 583, 174, 602)
ASSETS = Path(__file__).resolve().parent.parent / "assets"


@lru_cache(maxsize=2)
def mark_mask(name):
    with Image.open(ASSETS / f"hero_{name}_mark.png") as image:
        return image.convert("L")


def has_mark(image, name):
    if image.size != (360, 800):
        return False
    red, green, blue = image.crop(MARK_BOX).convert("RGB").split()
    mask = ImageChops.subtract(red, ImageChops.lighter(green, blue))
    mask = mask.point(lambda value: 255 if value > 40 else 0)
    return ImageChops.difference(mask, mark_mask(name)).getbbox() is None


def confirmed(action, cost, before, after):
    """Require a newly drawn action mark, and the precise debit for Call."""
    mark = "fold" if action == "fold" else "check"
    if not has_mark(after, mark) or has_mark(before, mark):
        return False
    if action != "call":
        return True
    try:
        return read_hero_stack(before) - read_hero_stack(after) == cost
    except ValueError:
        return False


class ServerAck:
    """Correlate one tap with a subsequent hero update in the same hand."""
    def __init__(self, table, action, cost, sent):
        self.hand, self.turn = table.hand, table.turn
        self.game, self.seat = table.game, table.hero
        self.action, self.sent = action, sent
        self.before = table.stacks.get(self.seat)
        self.cost = cost
        self.target = table.bets.get(self.seat, 0) + cost
        self.debit = None

    def observe(self, table, at, name, obj):
        if at <= self.sent:
            return None
        if at - self.sent > 2.5:
            return "timeout"
        if (table.game != self.game or table.hero != self.seat or
                table.hand != self.hand or table.turn != self.turn or
                name in ("connect", "game", "game_reset", "deal", "restore", "win", "disconnect")):
            return "interrupted"
        if name == "chip" and obj["p"] == self.seat:
            if (not self.cost or self.before is None or obj["b"] != self.before - self.cost
                    or obj["c"] != self.target):
                return "mismatch"
            self.debit = {"c": obj["c"], "b": obj["b"], "at": at}
        if name == "mode":
            mode = obj.get(str(self.seat))
            if mode is None or mode == 2:
                return None
            expected = {"fold": 3, "check": 4, "call": 5, "raise": 6}[self.action]
            if mode == expected and (not self.cost or self.debit):
                return "confirmed"
            return "mismatch"
        return None
