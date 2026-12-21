"""Common state machine for passive replay and the ADB executor."""
import time

from .confirmation import ServerAck
from .control import network_action
from .wire import Table
from .opponents import OpponentModel


class Pilot:
    def __init__(self, log, calls, raises, replay=False):
        self.table = Table()
        self.log, self.calls, self.raises = log, calls, raises
        self.replay = replay
        self.pending = self.plan = self.blocked = None
        self.attempted = self.sent = self.confirmed = 0
        self.last_sent_turn = 0
        self.opponent_models = {}
        self.observed_opponent_modes = {}

    def outcome(self, status, at, mode=None):
        ack = self.pending
        self.log(status, at=at, action=ack.action, turn=ack.turn, seat=ack.seat,
                 mode=mode, chip=ack.debit, tap_to_event_ms=round((at-ack.sent)*1000))
        if status != "confirmed":
            self.blocked = ack.hand
        else:
            self.confirmed += 1
        self.pending = None

    def tick(self, now):
        if self.pending and now > self.pending.sent + 2.5:
            self.outcome("timeout", now)

    def event(self, at, name, obj):
        t = self.table
        self.tick(at)
        previous_user = None
        previous_modes = dict(t.modes)
        changed_seat = None
        if name == "p":
            try:
                changed_seat = int(obj["p"])
                previous_user = t.player_ids.get(changed_seat)
            except (KeyError, TypeError, ValueError):
                pass
        error = t.update(at, name, obj)
        if changed_seat is not None:
            current_user = t.player_ids.get(changed_seat)
            if previous_user != current_user:
                # Open-lobby seats are transient: never carry reads from the
                # departing player to the newcomer occupying the same seat.
                self.opponent_models.pop(changed_seat, None)
                self.observed_opponent_modes.pop(changed_seat, None)
        if name == "mode" and not error:
            street = 0 if not t.board else 1 if len(t.board) == 3 else 2 if len(t.board) == 4 else 3
            for key, value in obj.items():
                try:
                    opponent_seat = int(key)
                except (TypeError, ValueError):
                    continue
                if opponent_seat == t.hero:
                    continue
                # Create the seat model as soon as we see a public status;
                # count an action only when a known prior status changes.
                model = self.opponent_models.setdefault(opponent_seat, OpponentModel())
                previous = self.observed_opponent_modes.get(opponent_seat)
                if previous is None:
                    previous = previous_modes.get(opponent_seat)
                action = ({3: "fold", 4: "check", 5: "call", 6: "raise"}.get(value)
                          if previous is not None and previous != value else None)
                self.observed_opponent_modes[opponent_seat] = value
                if action:
                    model.observe(action, street)
        if name in ("connect", "disconnect", "game", "restore", "order", "game_reset"):
            self.observed_opponent_modes.clear()
        if error or name in ("connect", "disconnect", "game", "restore", "order", "game_reset"):
            self.log("state", at=at, event=name if not error else "invalid",
                     hand=t.hand, seat=t.hero, reason=obj.get("reason") if name == "disconnect" else error)
        if self.pending:
            status = "interrupted" if error else self.pending.observe(t, at, name, obj)
            if status:
                mode = obj.get(str(self.pending.seat)) if name == "mode" else None
                self.outcome(status, at, mode)
        if self.plan and (t.turn_at is None or t.turn != self.plan[0]):
            self.plan = None
        # A seat-occupant update invalidates reads, but is not itself a fresh
        # turn event. Do not recreate the just-cleared model from this packet.
        if name == "p":
            return
        if (t.turn_at is None or t.turn == self.attempted or self.pending
                or self.blocked == t.hand):
            return
        self.attempted = t.turn
        try:
            state = t.state()
            if not self.replay and not 0 <= time.time()-at < 1:
                raise ValueError("stale_event")
            active_opponents = sorted((t.dealt - t.folded) - {t.hero})
            street = 0 if not t.board else 1 if len(t.board) == 3 else 2 if len(t.board) == 4 else 3
            range_fractions = [
                self.opponent_models.setdefault(s, OpponentModel()).range_fraction(street)
                for s in active_opponents
            ]
            action, cost = network_action(state, self.calls, self.raises,
                                          range_fractions=range_fractions)
        except ValueError as exc:
            self.log("skip", turn=t.turn, at=at, reason=str(exc))
            return
        self.plan = (t.turn, state, action, cost)
        self.log("decision", turn=t.turn, hand=t.hand, at=at, state=state,
                 action=action, cost=cost, range_fractions=range_fractions,
                 position=state.get("position"), dealer_seat=state.get("dealer_seat"))

    def register(self, at, action, cost, **details):
        t = self.table
        if self.pending or t.turn_at is None or t.turn == self.last_sent_turn:
            raise ValueError("unexpected_attempt")
        self.last_sent_turn = t.turn
        self.pending = ServerAck(t, action, cost, at)
        self.plan = None
        self.sent += 1
        if not self.replay:
            if action == "raise":
                self.raises -= cost
            else:
                self.calls -= cost
        self.log("historical_tap" if self.replay else "tap", turn=t.turn, at=at,
                 action=action, cost=cost, event_to_tap_ms=round((at-t.turn_at)*1000), **details)


def replay(path, pilot, attempts):
    from .pcap import Capture
    capture = Capture()
    with path.open("rb") as source:
        while chunk := source.read(16384):
            for at, name, obj in capture.feed(chunk):
                while attempts and attempts[0]["at"] <= at:
                    tap = attempts.pop(0)
                    action = tap["action"]
                    if action == "open_panel":
                        continue
                    try:
                        state = pilot.table.state()
                        if (pilot.pending or pilot.blocked == pilot.table.hand
                                or pilot.table.turn == pilot.last_sent_turn):
                            raise ValueError("duplicate_attempt")
                    except ValueError:
                        pilot.log("historical_unmatched", action=action, at=tap["at"])
                        continue
                    cost = state["call_cents"] if action == "call" else 0
                    if action == "raise":
                        cost = round(float(tap["amount"])*100) - state["paid"]
                    pilot.register(tap["at"], action, cost)
                pilot.event(at, name, obj)
    if not capture.header or capture.raw or capture.partial:
        pilot.log("truncated")
    if pilot.pending:
        pilot.tick(capture.latest)
        if pilot.pending:
            pilot.outcome("end_of_capture", capture.latest)
    if attempts:
        pilot.log("outside_capture", count=len(attempts))
