"""Public-action-only opponent estimates; never uses opponents' hidden cards."""
from dataclasses import dataclass, field


@dataclass
class OpponentModel:
    actions: int = 0
    raises: int = 0
    street_raises: dict = field(default_factory=dict)
    street_calls: dict = field(default_factory=dict)

    def observe(self, action, street):
        if action not in ("fold", "call", "check", "raise") or street not in range(4):
            raise ValueError("Invalid public action")
        self.actions += 1
        if action == "raise":
            self.raises += 1
            self.street_raises[street] = self.street_raises.get(street, 0) + 1
        if action == "call":
            self.street_calls[street] = self.street_calls.get(street, 0) + 1

    def range_fraction(self, street):
        if street not in range(4):
            raise ValueError("Invalid street")
        # Free-to-play prior: raises and calls are substantially wider because
        # chip cost is low and observed opponents often continue with weak hands.
        # fraction is the share of all starting hands retained by top_range();
        # larger values therefore mean a looser, wider opponent range.
        raises = self.street_raises.get(street, 0)
        calls = self.street_calls.get(street, 0)
        aggression = (2 + self.raises) / (6 + self.actions)
        if raises:
            return min(.98, .76 + .08 * (raises - 1) + .08 * aggression)
        if calls:
            return min(.92, .68 + .10 * aggression)
        # Unknown opponents start loose rather than being assumed tight.
        return .72
