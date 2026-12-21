"""Public-action-only opponent estimates; never uses opponents' hidden cards."""
from dataclasses import dataclass, field


@dataclass
class OpponentModel:
    actions: int = 0
    raises: int = 0
    street_raises: dict = field(default_factory=dict)
    street_calls: dict = field(default_factory=dict)
    street_actions: dict = field(default_factory=dict)
    # A bounded recent window lets reads react when a regular changes style.
    recent_actions: dict = field(default_factory=dict)
    window_size: int = 20

    def observe(self, action, street):
        if action not in ("fold", "call", "check", "raise") or street not in range(4):
            raise ValueError("Invalid public action")
        self.actions += 1
        self.street_actions[street] = self.street_actions.get(street, 0) + 1
        recent = self.recent_actions.setdefault(street, [])
        recent.append(action)
        if len(recent) > self.window_size:
            del recent[:-self.window_size]
        if action == "raise":
            self.raises += 1
            self.street_raises[street] = self.street_raises.get(street, 0) + 1
        if action == "call":
            self.street_calls[street] = self.street_calls.get(street, 0) + 1

    def range_fraction(self, street):
        if street not in range(4):
            raise ValueError("Invalid street")

        # Bayesian-smoothed, street-specific aggression estimate. The prior
        # corresponds to a loose free-play pool; small samples stay close to
        # that prior, while repeated raises widen the continuing range.
        # Use the rolling window, not lifetime counters: open-lobby regulars
        # can change style and newcomers should not inherit stale tendencies.
        recent = self.recent_actions.get(street, [])
        actions = len(recent)
        raises = sum(action == "raise" for action in recent)
        calls = sum(action == "call" for action in recent)
        if actions == 0:
            return .72

        # Beta(3, 5) prior: 37.5% raise frequency before observations.
        raise_rate = (3 + raises) / (8 + actions)
        if raises:
            return min(.98, max(.72, .68 + .40 * raise_rate))

        # A caller's range remains wide in a low-cost pool, but repeated calls
        # without raises should not be mistaken for unlimited raising aggression.
        if calls:
            call_rate = (3 + calls) / (8 + actions)
            return min(.92, max(.68, .64 + .32 * call_rate))
        return .72
