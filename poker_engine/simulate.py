"""Heads-up local evaluation. No application interaction."""
import argparse
import json
import random
from pathlib import Path
from pokerkit import Automation, NoLimitTexasHoldem
from .strategy import decide
from .strategy_v2 import decide as decide_v2
from .strategy_v3 import decide as decide_v3
from .strategy_v4 import decide as decide_v4
from .strategy_v5 import decide as decide_v5
from .opponents import OpponentModel
from .math import equity
from .ledger import HandResult, summarize
from dataclasses import asdict


def action_order(players, street):
    """Seat order used by PokerKit's configured blind layout."""
    if street == 0:
        return [1, 0] if players == 2 else list(range(2, players)) + [0, 1]
    return list(range(players))


def play_hand(seed, hero_seat, opponent, trials, players=2, version=1):
    random.seed(seed)  # PokerKit's default dealing uses the Python random module.
    rng = random.Random(seed ^ 0xA83F)
    if not 2 <= players <= 5 or not 0 <= hero_seat < players:
        raise ValueError("Invalid table size or seat")
    state = NoLimitTexasHoldem.create_state(tuple(Automation), True, 0, (1, 2), 2, 200, players)
    models = [OpponentModel() for _ in range(players)]
    steps = 0
    while state.status:
        steps += 1
        if steps > 200 or state.actor_index is None:
            raise RuntimeError("Unexpected game state")
        actor = state.actor_index
        call = state.checking_or_calling_amount
        lo = state.min_completion_betting_or_raising_to_amount
        hi = state.max_completion_betting_or_raising_to_amount
        if lo is None or not state.can_complete_bet_or_raise_to(lo):
            lo = hi = None
        if actor == hero_seat:
            hero = tuple(repr(c) for c in state.hole_cards[actor])
            board = tuple(repr(row[0]) for row in state.board_cards)
            active = sum(state.statuses)
            if version == 5:
                order = action_order(players, state.street_index)
                active_order = [seat for seat in order if state.statuses[seat]]
                opponents = [seat for seat in active_order if seat != actor]
                action = decide_v5(hero, board,
                                   [models[seat].range_fraction(state.street_index) for seat in opponents],
                                   state.total_pot_amount, call, lo, hi, hero_bet=state.bets[actor],
                                   position=active_order.index(actor), players=len(active_order),
                                   seed=seed * 1000 + steps, trials=trials)
            elif version == 4:
                action = decide_v4(hero, board, active - 1, state.total_pot_amount, call, lo, hi,
                                   hero_bet=state.bets[actor], seed=seed * 1000 + steps,
                                   trials=trials, range_fraction={"tight": .35, "loose": .8}.get(opponent, 1.0))
            elif version == 3:
                action = decide_v3(hero, board, active - 1, state.total_pot_amount, call, lo, hi,
                                   hero_bet=state.bets[actor], seed=seed * 1000 + steps,
                                   trials=trials, range_fraction={"tight": .35, "loose": .8}.get(opponent, 1.0),
                                   fold_rate={"calling": 0.0, "aggressive": .10, "tight": .35}.get(opponent, .2))
            elif version == 2:
                order = action_order(players, state.street_index)
                position = [seat for seat in order if state.statuses[seat]].index(actor)
                action = decide_v2(hero, board, active - 1, state.total_pot_amount, call, lo, hi,
                                   seed=seed * 1000 + steps, trials=trials,
                                   range_fractions=[{"tight": .35, "loose": .8}.get(opponent, 1.0)] * (active - 1),
                                   position=position, players=active)
            else:
                action = decide(hero, board, active - 1, state.total_pot_amount, call, lo, hi,
                                seed=seed * 1000 + steps, trials=trials)
            kind, amount = action.action, action.amount
        elif opponent == "baseline":
            hole = tuple(repr(c) for c in state.hole_cards[actor])
            board = tuple(repr(row[0]) for row in state.board_cards)
            order = [seat for seat in action_order(players, state.street_index) if state.statuses[seat]]
            decision = decide_v2(hole, board, len(order) - 1, state.total_pot_amount, call, lo, hi,
                                 seed=seed * 1000 + steps, trials=trials,
                                 range_fractions=[1.0] * (len(order) - 1),
                                 position=order.index(actor), players=len(order))
            kind, amount = decision.action, decision.amount
        elif opponent in ("tight", "loose"):
            hole = tuple(repr(c) for c in state.hole_cards[actor])
            board = tuple(repr(row[0]) for row in state.board_cards)
            strength = equity(hole, board, opponents=1, trials=20,
                              seed=seed * 1000 + steps).share
            threshold = .68 if opponent == "tight" else .48
            amount = lo
            if lo is not None and strength >= threshold + .12:
                kind = "raise"
            elif call and strength < threshold and call > state.total_pot_amount * .2:
                kind = "fold"
            else:
                kind = "call"
        else:
            amount = lo
            if opponent == "aggressive" and lo is not None and rng.random() < .65:
                kind = "raise"
            elif opponent == "random" and call and rng.random() < .4:
                kind = "fold"
            else:
                kind = "call"
        public_action = kind if kind != "call" or call else "check"
        models[actor].observe(public_action, state.street_index)
        if kind == "raise":
            state.complete_bet_or_raise_to(amount)
        elif kind == "fold" and call:
            state.fold()
        else:
            state.check_or_call()
    return state.stacks[hero_seat] - 200


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hands", type=int, default=100)
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--trials", type=int, default=50)
    parser.add_argument("--opponent", choices=["calling", "aggressive", "random", "tight", "loose", "baseline"], default="calling")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--players", type=int, choices=range(2, 6), default=2)
    parser.add_argument("--version", type=int, choices=[1, 2, 3, 4, 5], default=1)
    parser.add_argument("--ledger", type=Path, help="Write per-hand results to a new JSONL file")
    args = parser.parse_args()
    if args.hands < 2 or args.trials < 1:
        parser.error("At least two hands and one trial required")
    if args.ledger and args.ledger.exists():
        parser.error("Ledger already exists; choose a new path")
    hands = []
    for i in range(args.hands):
        net = play_hand(args.seed + i, i % args.players, args.opponent, args.trials,
                        args.players, args.version)
        hands.append(HandResult(str(args.seed + i), 20000, (200 + net) * 100, 200))
    if args.ledger:
        args.ledger.parent.mkdir(parents=True, exist_ok=True)
        with args.ledger.open("x", encoding="utf-8") as f:
            for hand in hands:
                f.write(json.dumps(asdict(hand)) + "\n")
    stats = summarize(hands)
    report = dict(hands=args.hands, seed=args.seed, trials=args.trials,
                  players=args.players, version=args.version,
                  opponent=args.opponent, bb_per_100=stats["bb_per_100"],
                  approximate_95pct_interval=stats["approximate_95pct_interval"])
    output = json.dumps(report, indent=2)
    print(output)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output + "\n")


if __name__ == "__main__":
    main()
