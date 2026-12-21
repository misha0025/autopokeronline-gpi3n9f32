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
        # A weak prior keeps a single observation from collapsing the range.
        aggression = (2 + self.raises) / (6 + self.actions)
        raises = self.street_raises.get(street, 0)
        calls = self.street_calls.get(street, 0)
        if raises:
            return min(.95, max(.18, .38 + .65 * aggression - .10 * (raises - 1)))
        if calls:
            return min(.98, .60 + .55 * aggression)
        return .90
