"""Range- and position-aware strategy used by the live pilot.

Position is supplied only when the five-seat blind pattern supports inference.
Raises remain limited to the server-verified minimum raise; continuation-bet
logic is withheld until a verified preflop-aggressor signal is available.
"""
from .math import equity, required_equity
from .ranges import top_range
from .strategy_v1 import Decision


def _equity_estimate(hero, board, opponents, ranges, seed, trials, boundaries=()):
    """Refine Monte Carlo only when the first estimate is close to a decision edge."""
    first = equity(hero, board, opponents=opponents, trials=trials,
                   seed=seed, ranges=ranges)
    if not boundaries or min(abs(first.share - edge) for edge in boundaries) > .025:
        return first.share
    extra_trials = max(300, trials * 2)
    extra = equity(hero, board, opponents=opponents, trials=extra_trials,
                   seed=seed + 104729, ranges=ranges)
    return (first.share * first.trials + extra.share * extra.trials) / (first.trials + extra.trials)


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

    can_raise = (min_raise_to is not None and max_raise_to is not None
                 and 0 < min_raise_to <= max_raise_to)
    late_position = position / max(1, players - 1)
    # Free-play chips have low risk premium: avoid over-folding to loose jams,
    # while retaining a small multiway penalty because equity is shared.
    margin = min(.015, .005 + .003 * (opponents - 1))
    call_threshold = required_equity(pot, to_call) + margin if to_call else None

    raise_threshold = None
    if can_raise and not board:
        # Position is ordered from earliest to latest preflop action.
        raise_threshold = min(
            .82,
            ((.43 - .08 * late_position) if to_call == 0
             else (.66 - .08 * late_position)) + .012 * (opponents - 1)
        )
    elif can_raise:
        raise_threshold = .49 - .025 * late_position

    # Refine estimates only near an action boundary; clear decisions retain the
    # fast path. This reduces Monte Carlo noise without slowing every turn.
    boundaries = [v for v in (call_threshold, raise_threshold) if v is not None]
    share = _equity_estimate(hero, board, opponents, ranges, seed, trials, boundaries)

    if can_raise:
        if not board and share >= raise_threshold:
            return Decision("raise", min_raise_to)
        if board:
            # Postflop value/protection raise: test a tighter plausible continue range.
            calling_ranges = [top_range(min(f, .45)) for f in fractions]
            value_threshold = (.55 if opponents == 1 else .51) - .02 * late_position
            value_share = _equity_estimate(
                hero, board, opponents, calling_ranges, seed + 1,
                max(80, trials // 2), (value_threshold,)
            )
            if share >= raise_threshold and value_share >= value_threshold:
                return Decision("raise", min_raise_to)

    if to_call == 0:
        return Decision("check")

    if share >= call_threshold:
        return Decision("call")
    return Decision("fold")
