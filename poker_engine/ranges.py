"""Simple preflop hand ordering for experimental opponent ranges."""
from functools import lru_cache
from itertools import combinations
from .math import DECK, RANKS


def strength(hand):
    a, b = hand
    x, y = sorted((RANKS.index(a[0]) + 2, RANKS.index(b[0]) + 2), reverse=True)
    if x == y:
        return 30 + x * 2.5
    gap = x - y
    return x * 2 + y + (3 if a[1] == b[1] else 0) - max(0, gap - 1) * 1.5


@lru_cache(maxsize=32)
def top_range(fraction):
    if not 0 < fraction <= 1:
        raise ValueError("Range fraction must be in (0, 1]")
    hands = sorted(combinations(DECK, 2), key=lambda h: (-strength(h), h))
    # Include all hands tied at the cutoff to avoid suit preference.
    cutoff = strength(hands[max(0, round(len(hands) * fraction) - 1)])
    return tuple(h for h in hands if strength(h) >= cutoff)
