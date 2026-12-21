"""Parse visible poker history into public actions. Uncertain history is discarded."""
from dataclasses import dataclass
import re
from .opponents import OpponentModel
from .reader import ocr_crop


@dataclass(frozen=True)
class Event:
    kind: str
    player: str = ""
    timestamp: str = ""


def parse_history(rows):
    """Rows are Vision observations from the history panel, in crop coordinates."""
    rows = sorted((r for r in rows if r["confidence"] >= .85), key=lambda r: (r["y"], r["x"]))
    times = [(r["y"], r["text"]) for r in rows if re.fullmatch(r"\d\d:\d\d:\d\d", r["text"])]
    events = []
    for row in rows:
        text = row["text"].strip()
        match = re.search(r"\b(Dealer|Fold|Check|Call|Raise|Bet|Table|Win)\b(.*)", text, re.I)
        if not match:
            continue
        kind, tail = match.group(1).lower(), match.group(2)
        player = ""
        if kind in ("dealer", "fold", "check", "call", "raise", "bet", "win"):
            if "-" not in tail:
                continue
            player = tail.split("-", 1)[1].strip()
            if not player:
                continue
        nearby = [(abs(y - row["y"]), stamp) for y, stamp in times if abs(y - row["y"]) < .035]
        stamp = min(nearby)[1] if nearby else ""
        events.append(Event(kind, player, stamp))
    return events


def read_history(image, box):
    return parse_history(ocr_crop(image, box, 2))


class HistoryModels:
    """Incrementally consume overlapping, ordered history snapshots.

    Caller must verify that the history panel belongs to the current table and
    map exact player names to seats. A missing overlap invalidates the models.
    """
    def __init__(self):
        self.previous = []
        self.models = {}
        self.street = None

    def update(self, events):
        events = list(events)
        if not events:
            return False
        if not self.previous:
            starts = [i for i, e in enumerate(events) if e.kind == "dealer"]
            if not starts:
                return False
            new = events[starts[-1]:]
        else:
            overlap = max((n for n in range(1, min(len(self.previous), len(events)) + 1)
                           if self.previous[-n:] == events[:n]), default=0)
            if not overlap:
                self.previous, self.models, self.street = [], {}, None
                return False
            new = events[overlap:]
        for event in new:
            if event.kind == "dealer":
                self.street = 0
            elif event.kind == "table" and self.street is not None:
                self.street = min(3, self.street + 1)
            elif event.kind in ("fold", "check", "call", "raise", "bet") and self.street is not None:
                model = self.models.setdefault(event.player, OpponentModel())
                model.observe("raise" if event.kind == "bet" else event.kind, self.street)
        self.previous = events
        return self.street is not None

    def fractions(self, names, street):
        if self.street != street:
            raise ValueError("History street is not verified")
        return [self.models.get(name, OpponentModel()).range_fraction(street) for name in names]
