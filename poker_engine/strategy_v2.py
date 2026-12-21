"""Experimental range-aware strategy for local evaluation."""
from .math import equity, required_equity
from .ranges import top_range
from .strategy_v1 import Decision


def decide(hero, board, opponents, pot, to_call, min_raise_to, max_raise_to,
           seed=0, trials=100, range_fractions=None, position=0, players=2):
    if min(pot, to_call) < 0 or players < 2 or not 1 <= opponents < players:
        raise ValueError("Invalid state")
    fractions = range_fractions or [1.0] * opponents
    if len(fractions) != opponents:
        raise ValueError("One range per opponent required")
    ranges = [top_range(f) if f < 1 else None for f in fractions]
    # Mixed random and restricted ranges use the same explicit representation.
    if any(r is not None for r in ranges):
        ranges = [r if r is not None else top_range(1) for r in ranges]
    else:
        ranges = None
    e = equity(hero, board, opponents=opponents, trials=trials, seed=seed, ranges=ranges).share
    # Position affects the margin for uncertain non-all-in calls.
    margin = .015 + .015 * max(0, players - 2) / max(1, players - 1)
    margin *= 1 - .5 * max(0, min(position, players - 1)) / max(1, players - 1)
    if min_raise_to is not None and max_raise_to is not None and 0 < min_raise_to <= max_raise_to:
        if e >= min(.90, .62 + .025 * (opponents - 1)):
            return Decision("raise", min_raise_to)
    if to_call == 0:
        return Decision("check")
    if e >= required_equity(pot, to_call) + margin:
        return Decision("call")
    return Decision("fold")
