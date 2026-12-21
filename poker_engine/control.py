"""Guarded input for verified call/fold screens."""
from .reader import read_frame


def choose_action(state, opponents):
    if state["call_cents"] == 0:
        return "check"
    from .strategy_v2 import decide
    decision = decide(state["hero"], state["board"], opponents, state["pot_cents"],
                      state["call_cents"], None, None, trials=300, players=opponents + 1)
    return decision.action


def verified_state(first, second, opponents):
    """Return state and opponent count only for matching readable frames."""
    a, b = read_frame(first), read_frame(second)
    if a != b:
        raise ValueError("Screen changed")
    if opponents is None:
        from .seats import active_opponents
        opponents = active_opponents(first)
        if opponents != active_opponents(second):
            raise ValueError("Opponent count changed")
    if a["call_cents"] < 0 or a["pot_cents"] < a["call_cents"]:
        raise ValueError("Invalid amounts")
    return a, opponents


def verified_action(first, second, opponents, remaining_call_cents):
    """Return a tap only for two matching, readable frames."""
    state, opponents = verified_state(first, second, opponents)
    tap, cost = action_for_state(state, opponents, remaining_call_cents)
    return tap, cost, state


def action_for_state(state, opponents, remaining_call_cents):
    """Choose a supported action from an already verified state."""
    action = choose_action(state, opponents)
    if action == "check" and state["call_cents"] == 0:
        return (180, 735), 0
    if action == "call":
        if state["call_cents"] > remaining_call_cents:
            raise ValueError("Call budget exhausted")
        return (180, 735), state["call_cents"]
    if action == "fold":
        return (60, 735), 0
    raise ValueError("Unsupported action")


def network_action(state, call_budget, raise_budget, range_fractions=None):
    """Strategy v2 with an optional, verified Min raise. Return action and debit."""
    from .strategy_v2 import decide
    lo, hi = state["bounds"] or (None, None)
    stack, paid = state["stack"], state["paid"]
    price = state["call_cents"]
    if (lo is None or stack is None or hi != stack + paid or
            not price < lo - paid <= raise_budget or lo >= hi):
        lo = hi = None
    opponents = state["opponents"]
    players = state.get("players", opponents + 1)
    position = state.get("position")
    if position is None:
        position = (players - 1) // 2
    decision = decide(state["hero"], state["board"], opponents, state["pot_cents"],
                      price, lo, hi, trials=300, players=players,
                      position=position, range_fractions=range_fractions)
    if decision.action == "raise" and lo and decision.amount == lo:
        return "raise", lo - paid
    if decision.action == "call":
        if price == stack or price > call_budget:
            raise ValueError("all_in_or_call_budget")
        return "call", price
    if decision.action in ("fold", "check"):
        return decision.action, 0
    raise ValueError("unsupported_action")
