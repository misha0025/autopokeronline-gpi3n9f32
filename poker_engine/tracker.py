"""Resumable accounting for explicit, verified hand boundaries."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import tempfile
from .ledger import HandResult, append_result, load_results


@dataclass
class OpenHand:
    hand_id: str
    start_cents: int
    big_blind_cents: int
    adjustment_cents: int = 0


class HandTracker:
    """Single-writer tracker. The caller must verify start and settlement boundaries."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.state_path = self.directory / "open-hand.json"
        self.ledger_path = self.directory / "hands.jsonl"

    def current(self):
        if not self.state_path.exists():
            return None
        return OpenHand(**json.loads(self.state_path.read_text(encoding="utf-8")))

    def _save(self, hand):
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.directory,
                                         delete=False) as f:
            json.dump(asdict(hand), f)
            f.write("\n")
            f.flush()
            temp = Path(f.name)
        temp.replace(self.state_path)

    def begin(self, hand_id, start_cents, big_blind_cents):
        if self.current() is not None:
            raise ValueError("A hand is already open")
        if not hand_id or start_cents < 0 or big_blind_cents <= 0:
            raise ValueError("Invalid hand start")
        if any(h.hand_id == hand_id for h in load_results(self.ledger_path)):
            raise ValueError("Hand already settled")
        self._save(OpenHand(hand_id, start_cents, big_blind_cents))

    def adjust(self, cents):
        hand = self.current()
        if hand is None:
            raise ValueError("No open hand")
        hand.adjustment_cents += cents
        self._save(hand)

    def finish(self, end_cents):
        hand = self.current()
        if hand is None:
            raise ValueError("No open hand")
        result = HandResult(hand.hand_id, hand.start_cents, end_cents,
                            hand.big_blind_cents, hand.adjustment_cents)
        existing = [h for h in load_results(self.ledger_path) if h.hand_id == hand.hand_id]
        if existing:
            # Recover if the process stopped after append and before clearing state.
            if existing != [result]:
                raise ValueError("Conflicting settled result")
        else:
            append_result(self.ledger_path, result)
        self.state_path.unlink()
        return result

    def abort(self):
        """Discard an unverified open hand without recording a result."""
        if self.current() is None:
            raise ValueError("No open hand")
        self.state_path.unlink()
