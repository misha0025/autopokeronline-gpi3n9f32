"""Hold'em equity estimates and chip EV calculations."""
from dataclasses import dataclass
import random
from pokerkit import StandardHighHand

RANKS = "23456789TJQKA"
SUITS = "cdhs"
DECK = tuple(r + s for r in RANKS for s in SUITS)


def cards(value):
    """Parse compact strings such as 'AsKd' or sequences of card strings."""
    result = tuple(value[i:i+2] for i in range(0, len(value), 2)) if isinstance(value, str) else tuple(value)
    if any(c not in DECK for c in result) or len(set(result)) != len(result):
        raise ValueError("Invalid or duplicate cards")
    return result


@dataclass(frozen=True)
class Equity:
    share: float
    wins: int
    ties: int
    trials: int


def equity(hero, board=(), opponents=1, trials=2000, seed=0, ranges=None):
    """Monte Carlo equity. Optional ranges contain allowed two-card hands per opponent."""
    hero, board = cards(hero), cards(board)
    if len(hero) != 2 or len(board) not in (0, 3, 4, 5):
        raise ValueError("Expected two hole cards and 0, 3, 4 or 5 board cards")
    known = set(hero + board)
    if len(known) != len(hero + board) or not 1 <= opponents <= 8 or trials < 1:
        raise ValueError("Invalid game state")
    if ranges is not None and len(ranges) != opponents:
        raise ValueError("One range per opponent required")
    parsed = None
    if ranges is not None:
        parsed = []
        for group in ranges:
            hands = set()
            for hand in group:
                hand = cards(hand)
                if len(hand) != 2:
                    raise ValueError("Range entries must contain two cards")
                if not known.intersection(hand):
                    hands.add(tuple(sorted(hand)))
            if not hands:
                raise ValueError("Empty range after card removal")
            parsed.append(sorted(hands))
    rng = random.Random(seed)
    remaining = sorted(set(DECK) - known)
    share = 0.0
    wins = ties = 0
    for _ in range(trials):
        # Rejection sampling preserves uniform joint combinations conditional on no overlap.
        for attempt in range(1000):
            if parsed is None:
                draw = rng.sample(remaining, 2 * opponents + 5 - len(board))
                hands = [tuple(draw[2*i:2*i+2]) for i in range(opponents)]
                runout = tuple(draw[2*opponents:])
                break
            hands = [rng.choice(group) for group in parsed]
            used = set(c for hand in hands for c in hand)
            if len(used) == 2 * opponents:
                runout = tuple(rng.sample(sorted(set(remaining) - used), 5 - len(board)))
                break
        else:
            raise ValueError("Opponent ranges overlap too heavily")
        full_board = board + runout
        def score(hand):
            return StandardHighHand.from_game("".join(hand), "".join(full_board))
        ours = score(hero)
        other = [score(hand) for hand in hands]
        best = max(other)
        if ours > best:
            wins += 1
            share += 1
        elif ours == best:
            ties += 1
            share += 1 / (1 + sum(h == ours for h in other))
    return Equity(share / trials, wins, ties, trials)


def required_equity(pot_before_call, call):
    """Pot includes the opponent's outstanding bet."""
    if pot_before_call < 0 or call < 0 or pot_before_call + call <= 0:
        raise ValueError("Invalid pot or call")
    return call / (pot_before_call + call)


def call_ev(equity_share, pot_before_call, call):
    if not 0 <= equity_share <= 1:
        raise ValueError("Equity must be between zero and one")
    required_equity(pot_before_call, call)
    return equity_share * (pot_before_call + call) - call
