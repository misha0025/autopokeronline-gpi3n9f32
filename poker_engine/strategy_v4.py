"""Conservative value-betting experiment for loose virtual-chip tables."""
from .math import equity, required_equity
from .ranges import top_range
from .strategy_v1 import Decision


def decide(hero, board, opponents, pot, to_call, min_raise_to, max_raise_to,
           hero_bet=0, seed=0, trials=100, range_fraction=1.0, position=0):
    if opponents < 1 or min(pot, to_call, hero_bet) < 0:
        raise ValueError("Invalid state")
    ranges = [top_range(range_fraction)] * opponents if range_fraction < 1 else None
    share = equity(hero, board, opponents, trials, seed, ranges).share
    # Value bets require strength against a narrower calling range.
    if min_raise_to is not None and max_raise_to is not None and min_raise_to <= max_raise_to:
        calling = [top_range(min(.45, range_fraction))] * opponents
        value_share = equity(hero, board, opponents, trials, seed + 1, calling).share
        threshold = .63 if opponents == 1 else .58
        if value_share >= threshold and share >= .58:
            target = min(max_raise_to, max(min_raise_to, hero_bet + to_call + round(pot / 3)))
            if target - hero_bet > to_call:
                return Decision("raise", target)
    if not to_call:
        return Decision("check")
    margin = 0 if len(board) == 5 else .025
    return Decision("call" if share >= required_equity(pot, to_call) + margin else "fold")
