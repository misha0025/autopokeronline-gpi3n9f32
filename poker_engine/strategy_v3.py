"""Experimental chip-EV strategy. Validate against held-out opponents before use."""
from .math import equity
from .ranges import top_range
from .strategy_v1 import Decision


def decide(hero, board, opponents, pot, to_call, min_raise_to, max_raise_to,
           hero_bet=0, seed=0, trials=100, range_fraction=1.0, fold_rate=.15):
    if opponents < 1 or min(pot, to_call, hero_bet) < 0:
        raise ValueError("Invalid state")
    if not 0 <= fold_rate <= 1 or not 0 < range_fraction <= 1:
        raise ValueError("Invalid opponent model")
    ranges = [top_range(range_fraction)] * opponents if range_fraction < 1 else None
    share = equity(hero, board, opponents, trials, seed, ranges).share
    # Discount equity realization before the river to account for future bets.
    realization = 1 if len(board) == 5 else .90 if len(board) == 4 else .82
    call_value = share * realization * (pot + to_call) - to_call
    best = Decision("check" if to_call == 0 else "fold")
    # Checking retains the current pot equity. A raise must beat that option.
    best_value = share * realization * pot if to_call == 0 else 0.0
    if to_call and call_value > 0:
        best, best_value = Decision("call"), call_value
    if min_raise_to is None or max_raise_to is None or min_raise_to > max_raise_to:
        return best
    target = min(max_raise_to, max(min_raise_to, hero_bet + to_call + round(pot * .5)))
    cost = target - hero_bet
    if cost <= to_call:
        return best
    # Assume the whole field calls if nobody folds. This is a conservative approximation.
    called_fraction = min(range_fraction, .55)
    called_ranges = [top_range(called_fraction)] * opponents
    called_share = equity(hero, board, opponents, trials, seed + 1, called_ranges).share
    all_fold = fold_rate ** opponents
    final_pot = pot + cost + opponents * max(0, cost - to_call)
    raise_value = all_fold * pot + (1 - all_fold) * (called_share * realization * final_pot - cost)
    if raise_value > best_value:
        return Decision("raise", target)
    return best
