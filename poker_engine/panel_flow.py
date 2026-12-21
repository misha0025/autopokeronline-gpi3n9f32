"""Optional calibrated raise workflow. The caller supplies verified screen I/O."""
from .raise_panel import panel_bounds, set_and_confirm
from .strategy_v4 import decide


def plan_with_panel(state, opponents, profile, raise_budget, screenshot, tap,
                    bounds=panel_bounds, confirm=set_and_confirm, strategy=decide):
    """Open a known dialog, plan using its bounds, then cancel or confirm it.

    The caller must verify the original action screen immediately before calling.
    Returns (action, cost_cents). Non-raise actions are not tapped here.
    """
    if not state["raise_visible"] or raise_budget <= 0:
        raise ValueError("Raise unavailable")
    tap(*profile.open_point)
    image = screenshot()
    # Do not touch the screen if the calibrated panel cannot be identified.
    low, high, bet = bounds(image, profile)
    decision = strategy(state["hero"], state["board"], opponents, state["pot_cents"],
                        state["call_cents"], low, high, hero_bet=bet, trials=300)
    cost = decision.amount - bet if decision.action == "raise" else 0
    if decision.action != "raise" or cost > raise_budget:
        if decision.action == "raise":
            decision = strategy(state["hero"], state["board"], opponents, state["pot_cents"],
                                state["call_cents"], None, None, hero_bet=bet, trials=300)
        tap(*profile.panel.cancel)
        return decision.action, 0
    try:
        # Budget is expressed as a total street amount for the slider.
        confirm(profile.panel, decision.amount, low, high, raise_budget + bet, screenshot, tap)
    except ValueError:
        # The cancel coordinate is safe only while the panel marker still matches.
        from .raise_panel import read_panel
        try:
            read_panel(screenshot(), profile.panel)
        except ValueError:
            raise ValueError("Panel state unknown; inspect before continuing") from None
        tap(*profile.panel.cancel)
        raise
    return "raise", cost
