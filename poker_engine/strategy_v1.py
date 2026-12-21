"""Experimental local baseline. Raise amounts are total bets on the street."""
from dataclasses import dataclass
from .math import equity, required_equity


@dataclass(frozen=True)
class Decision:
    action: str
    amount: int | None = None


def decide(hero, board, opponents, pot, to_call, min_raise_to, max_raise_to,
           seed=0, trials=100):
    """Baseline against uniformly random hands. Raise bounds must come from the game."""
    if min(pot, to_call) < 0:
        raise ValueError("Negative pot or call")
    e = equity(hero, board, opponents=opponents, trials=trials, seed=seed).share
    # Conservative value betting. Equity against a random hand is not calling-range equity.
    if min_raise_to is not None and max_raise_to is not None and e >= .72:
        if 0 < min_raise_to <= max_raise_to:
            return Decision("raise", min_raise_to)
    if to_call == 0:
        return Decision("check")
    if e >= required_equity(pot, to_call):
        return Decision("call")
    return Decision("fold")
