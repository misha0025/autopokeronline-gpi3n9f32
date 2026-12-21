"""Conservative hand-boundary detection from explicit idle and active observations."""
from dataclasses import dataclass
import time
import uuid
from .tracker import HandTracker


@dataclass(frozen=True)
class Observation:
    kind: str  # idle, active, unknown
    stack_cents: int | None = None
    cards: tuple = ()


class BoundaryMonitor:
    """Only settle hands bracketed by stable, observed idle stacks.

    A gap, changed hole cards, or unknown screen invalidates the open interval.
    External top-ups must be recorded with adjust() by the caller.
    """
    def __init__(self, tracker: HandTracker, big_blind_cents, max_gap=8):
        if big_blind_cents <= 0 or max_gap <= 0:
            raise ValueError("Invalid monitor settings")
        if tracker.current():
            raise ValueError("Unresolved open hand; inspect tracker before resuming")
        self.tracker = tracker
        self.bb = big_blind_cents
        self.max_gap = max_gap
        self.last_time = None
        self.last_recognized = None
        self.anchor = None
        self.idle_candidate = None
        self.active_cards = None

    def _invalidate(self):
        if self.tracker.current():
            self.tracker.abort()
        self.anchor = self.idle_candidate = self.active_cards = None

    def observe(self, obs, now=None):
        now = time.monotonic() if now is None else now
        if self.last_time is not None and (now < self.last_time or now - self.last_time > self.max_gap):
            self._invalidate()
        self.last_time = now
        if obs.kind == "unknown" or (obs.kind == "retained" and obs.cards != self.active_cards):
            self.idle_candidate = None
            if self.last_recognized is not None and now - self.last_recognized > self.max_gap:
                self._invalidate()
            # Unknown animation frames cannot establish a boundary.
            return None
        self.last_recognized = now
        if obs.kind == "retained":
            self.idle_candidate = None
            return None
        if obs.kind == "active":
            self.idle_candidate = None
            if len(obs.cards) != 2:
                self._invalidate()
                return None
            if self.active_cards and self.active_cards != obs.cards:
                self._invalidate()
                return None
            if self.anchor is not None and self.active_cards is None:
                self.tracker.begin(uuid.uuid4().hex, self.anchor, self.bb)
                self.active_cards = obs.cards
            return None
        if obs.kind != "idle" or obs.stack_cents is None or obs.stack_cents < 0:
            self._invalidate()
            return None
        if self.idle_candidate != obs.stack_cents:
            self.idle_candidate = obs.stack_cents
            return None
        result = None
        if self.active_cards is not None:
            result = self.tracker.finish(obs.stack_cents)
            self.active_cards = None
        self.anchor = obs.stack_cents
        return result

    def adjust(self, cents):
        self.tracker.adjust(cents)
