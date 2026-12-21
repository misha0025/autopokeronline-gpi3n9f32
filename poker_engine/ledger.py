"""Settled-hand accounting in integer hundredths of a chip."""
from dataclasses import dataclass, asdict
import json
from pathlib import Path
import statistics


@dataclass(frozen=True)
class HandResult:
    hand_id: str
    start_cents: int
    end_cents: int
    big_blind_cents: int
    adjustment_cents: int = 0

    def __post_init__(self):
        if not self.hand_id or min(self.start_cents, self.end_cents) < 0 or self.big_blind_cents <= 0:
            raise ValueError("Invalid settled hand")

    @property
    def net_bb(self):
        # Positive adjustments are external chip additions, such as a rebuy.
        return (self.end_cents - self.start_cents - self.adjustment_cents) / self.big_blind_cents


def summarize(hands):
    hands = list(hands)
    if len({h.hand_id for h in hands}) != len(hands):
        raise ValueError("Duplicate hand ID")
    values = [h.net_bb for h in hands]
    n = len(values)
    mean = statistics.mean(values) if n else 0
    se = statistics.stdev(values) / n ** .5 if n > 1 else None
    return {"hands": n, "net_bb": sum(values), "bb_per_100": 100 * mean if n else None,
            "approximate_95pct_interval": [100 * (mean - 1.96 * se), 100 * (mean + 1.96 * se)]
            if se is not None else None}


def append_result(path, hand):
    """Append a settled result once. Refuse duplicates in an existing journal."""
    path = Path(path)
    existing = load_results(path)
    if any(h.hand_id == hand.hand_id for h in existing):
        raise ValueError("Duplicate hand ID")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(hand)) + "\n")


def load_results(path):
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [HandResult(**json.loads(line)) for line in f if line.strip()]
