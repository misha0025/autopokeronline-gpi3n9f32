"""Range-aware, position-agnostic strategy used by the live pilot.

The live event stream does not expose a verified dealer/button position or a
reliable preflop-aggressor marker, so this version deliberately avoids inventing
those inputs. Raises remain limited to the server-verified minimum raise.
"""
from .math import equity, required_equity
from .ranges import top_range
from .strategy_v1 import Decision


def decide(hero, board, opponents, pot, to_call, min_raise_to, max_raise_to,
           seed=0, trials=100, range_fractions=None, position=0, players=2):
    if (min(pot, to_call) < 0 or players < 2 or not 1 <= opponents < players
            or type(position) is not int or not 0 <= position < players):
        raise ValueError("Invalid state")
    fractions = range_fractions or [1.0] * opponents
    if len(fractions) != opponents or any(not 0 < f <= 1 for f in fractions):
        raise ValueError("One valid range per opponent required")

    ranges = [top_range(f) if f < 1 else None for f in fractions]
    if any(r is not None for r in ranges):
        ranges = [r if r is not None else top_range(1) for r in ranges]
    else:
        ranges = None

    share = equity(hero, board, opponents=opponents, trials=trials,
                   seed=seed, ranges=ranges).share

    can_raise = (min_raise_to is not None and max_raise_to is not None
                 and 0 < min_raise_to <= max_raise_to)

    if can_raise:
        if not board:
            # Position is ordered from earliest to latest preflop action.
            late_position = position / max(1, players - 1)
            open_threshold = ((.68 - .13 * late_position) if to_call == 0
                              else (.76 - .08 * late_position)) + .025 * (opponents - 1)
            if share >= min(.82, open_threshold):
                return Decision("raise", min_raise_to)
        else:
            # Postflop value/protection raise: check strength against a tighter
            # plausible continue range as well as against the full prior range.
            calling_ranges = [top_range(min(f, .45)) for f in fractions]
            value_share = equity(
                hero, board, opponents=opponents, trials=max(80, trials // 2),
                seed=seed + 1, ranges=calling_ranges
            ).share
            late_position = position / max(1, players - 1)
            value_threshold = (.64 if opponents == 1 else .59) - .02 * late_position
            if share >= (.58 - .015 * late_position) and value_share >= value_threshold:
                return Decision("raise", min_raise_to)

    if to_call == 0:
        return Decision("check")

    # Keep a small uncertainty cushion, but avoid the old 1.5-3% blanket tax.
    late_position = position / max(1, players - 1)
    margin = min(.025, .02 * (1 - late_position) + .005 * (opponents - 1))
    if share >= required_equity(pot, to_call) + margin:
        return Decision("call")
    return Decision("fold")
