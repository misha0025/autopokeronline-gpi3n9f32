"""Experimental strategy using only public actions and the hero's cards."""
from .math import equity, required_equity
from .ranges import top_range
from .strategy_v1 import Decision


def decide(hero, board, fractions, pot, to_call, min_raise_to, max_raise_to,
           hero_bet=0, position=0, players=2, seed=0, trials=100):
    if not fractions or any(not 0 < f <= 1 for f in fractions):
        raise ValueError("Invalid opponent ranges")
    if min(pot, to_call, hero_bet) < 0 or players < 2 or not 0 <= position < players:
        raise ValueError("Invalid game state")
    ranges = [top_range(f) if f < 1 else None for f in fractions]
    ranges = [r if r is not None else top_range(1) for r in ranges] if any(ranges) else None
    share = equity(hero, board, len(fractions), trials, seed, ranges).share
    # Earlier position has less information on future action.
    margin = .015 + .025 * (1 - position / (players - 1)) if len(board) < 5 else 0
    if min_raise_to is not None and max_raise_to is not None and min_raise_to <= max_raise_to:
        calling = [top_range(min(f, .45)) for f in fractions]
        value_share = equity(hero, board, len(fractions), trials, seed + 1, calling).share
        if share >= .58 and value_share >= (.64 if len(fractions) == 1 else .59):
            target = min(max_raise_to, max(min_raise_to, hero_bet + to_call + round(pot / 3)))
            if target - hero_bet > to_call:
                return Decision("raise", target)
    if not to_call:
        return Decision("check")
    return Decision("call" if share >= required_equity(pot, to_call) + margin else "fold")
