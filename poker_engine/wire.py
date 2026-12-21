"""State from server events. Money is always in hundredths. Never log raw events."""
from collections import Counter
from .math import DECK


def integer(value, maximum=2**63-1):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError("unknown_number")
    return value


def seat(value):
    return integer(value, 4)


def card(code):
    if type(code) is not int or not 0 <= code < len(DECK):
        raise ValueError("unknown_card")
    return DECK[code]


def modes(obj):
    if not isinstance(obj, dict) or set(obj) - set("01234"):
        raise ValueError("unknown_seat")
    changes = {int(k): integer(v) for k, v in obj.items()}
    if set(changes.values()) - {0, 1, 2, 3, 4, 5, 6, 7, 8, 13}:
        raise ValueError("unknown_mode")
    return changes


class Table:
    def __init__(self):
        self.hand = self.turn = 0
        self.account = None
        self.leave()

    def leave(self):
        self.game = self.hero = self.position = None
        self.stacks = {}
        self.player_ids = {}
        self.clear()

    def clear(self):
        self.turn_at = self.rs = None
        self.hole, self.board = (), ()
        self.dealt, self.folded = set(), set()
        self.bets, self.modes = {}, {}
        self.pot = 0
        self.ready = self.await_board = False
        self.blinds = {}
        self.blind_window = False
        self.dealer = None

    def unseat(self):
        # The table can continue dealing after our seat has been vacated.
        self.stacks.pop(self.hero, None)
        self.hero = self.turn_at = self.rs = None
        self.hole = ()
        self.ready = False

    def infer_dealer(self):
        # Some feeds deliver chip snapshots before mode snapshots but the
        # blind-specific chip callback may be suppressed by a stale mode map.
        # Recover only while the preflop blind window is still open.
        if self.blind_window:
            for amount in (50, 100):
                seats = [p for p, value in self.bets.items() if value == amount]
                if len(seats) == 1:
                    self.blinds.setdefault(amount, seats[0])
        if 50 in self.blinds and 100 in self.blinds:
            small, big = self.blinds[50], self.blinds[100]
            # Five-seat tables number seats clockwise. Do not infer a button
            # from a malformed/non-adjacent blind pair.
            self.dealer = (small - 1) % 5 if big == (small + 1) % 5 else None

    def chip(self, row):
        p = seat(row["p"])
        contribution = integer(row["c"])
        stack = integer(row["b"])
        # Store the chip snapshot first: dealer inference can then recover
        # blind seats from either explicit blind events or the current bets.
        self.bets[p] = contribution
        self.stacks[p] = stack
        # In this five-seat lobby, SB/BB are exactly 50/100. Restrict inference
        # to the preflop blind window; don't gate on mode snapshots, which can
        # arrive before chip packets or be partial.
        if contribution in (50, 100) and self.blind_window and not self.board:
            self.blinds[contribution] = p
            self.infer_dealer()

    def update(self, at, name, obj):
        try:
            self.apply(at, name, obj)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            if name in {"authorized", "p", "player_pos", "game"}:
                self.leave()
            if name in {"chip", "bchip", "win", "restore"}:
                self.stacks.clear()
            self.clear()
            return str(exc) if isinstance(exc, ValueError) else "unknown_schema"

    def apply(self, at, name, o):
        if name in ("connect", "disconnect"):
            self.leave()
            self.account = None
        elif name == "authorized":
            account = integer(o["id"])
            # Authorization may arrive after the game/table snapshot. Preserve
            # that state on first authorization; reset only on account switch.
            if self.account is not None and self.account != account:
                self.leave()
            self.account = account
        elif name == "game":
            self.leave()
            if (o["bet"], o["players"], o["type"], o["limits"]) != (100, 5, 1, 3):
                raise ValueError("unsupported_table")
            self.game = integer(o["id"])
        elif self.game is None:
            return
        elif name == "player_pos":
            self.position = seat(o["p"])
            if self.hero != self.position:
                self.unseat()
        elif name == "p":
            p = seat(o["p"])
            user = o["user"]
            if user and isinstance(user, dict) and type(user.get("id")) is int:
                self.player_ids[p] = integer(user["id"])
            else:
                self.player_ids.pop(p, None)
            if user and self.account is not None and integer(user["id"]) == self.account:
                if self.hero != p:
                    self.unseat()
                    self.hero = p
            elif p == self.hero:
                self.unseat()
            elif not user:
                self.stacks.pop(p, None)
                self.folded.add(p)
        elif name in ("game_reset", "win"):
            self.clear()
            if name == "win":
                # Never carry a winner's pre-payout balance into the next hand.
                for winner in o["w"]:
                    self.stacks.pop(seat(winner["p"]), None)
        elif name == "restore":
            # A snapshot can be mid-turn. Wait for a complete deal before acting.
            self.clear()
            self.stacks.clear()
            self.modes = modes(o["mode"])
            self.blind_window = False
            self.board = tuple(map(card, o["table"]["slots"]))
            self.pot = integer(o["bank"]["c"])
            for row in o["chip"]:
                self.chip(row)
            for row in o["hand"]:
                if seat(row["p"]) == self.hero:
                    self.hole = tuple(map(card, row["cards"]))
        elif name == "order":
            self.clear()
            self.hand += 1
            counts = Counter(seat(p) for p, _ in o["items"])
            if len(counts) < 2 or set(counts.values()) != {2}:
                raise ValueError("incomplete_order")
            self.dealt = set(counts)
            self.blind_window = True
            if self.hero not in counts:
                return
            self.hole = tuple(card(v) for p, v in o["items"] if p == self.hero)
            self.ready = True
        elif name in ("chip", "bchip"):
            self.chip(o)
        elif name == "clh":
            p = seat(o["p"])
            self.folded.add(p)
            if p == self.hero:
                self.turn_at = self.rs = None
        elif name == "deal":
            self.turn_at = self.rs = None
            self.pot += sum(self.bets.values())
            self.bets.clear()
            self.await_board = True
        elif name in ("table", "t"):
            if self.ready and self.hero not in self.folded and not self.await_board:
                raise ValueError("missing_deal")
            if name == "table":
                board = tuple(map(card, o["slots"]))
                if len(board) != (len(self.board)+1 if self.board else 3) or board[:len(self.board)] != self.board:
                    raise ValueError("board_gap")
            else:
                if o["slot"] != len(self.board) or len(self.board) not in (3, 4):
                    raise ValueError("board_gap")
                board = self.board + (card(o["card"]),)
            self.board = board
            self.turn_at = self.rs = None
            self.await_board = False
        elif name == "rs":
            lo, hi = integer(o["min"]), integer(o["max"])
            if not 0 < lo <= hi or type(o.get("bet", False)) is not bool:
                raise ValueError("unknown_raise")
            self.rs = (lo, hi) if o.get("b", {}).get("Min") == lo and not o.get("bet") else None
        elif name == "mode":
            changes = modes(o)
            self.infer_dealer()
            if any(m == 2 for m in changes.values()):
                self.blind_window = False
            self.modes.update(changes)
            self.folded.update(p for p, m in changes.items() if m == 3)
            if self.turn_at is not None and any(m == 2 and p != self.hero for p, m in changes.items()):
                if self.hero not in changes:
                    raise ValueError("missing_end_of_turn")
            if any(m == 2 and p != self.hero for p, m in changes.items()):
                self.turn_at = self.rs = None
            if self.hero in changes:
                if changes[self.hero] != 2:
                    self.turn_at = self.rs = None
                elif self.ready and self.turn_at is None:
                    self.turn += 1
                    self.turn_at = at
        elif name == "bank":
            if integer(o["c"]) != self.pot:
                raise ValueError("unknown_bank")
        elif name not in {"obs","d","uu","smile","buyin_show","buyin_hide","combo",
                          "clc","hand","p_on","p_off","gl","gd","g","bets","games"}:
            raise ValueError("unknown_event")

    def state(self):
        p = self.hero
        if (self.game is None or self.account is None or p is None or
                self.position not in (None, p) or self.turn_at is None or not self.ready
                or self.await_board or p not in self.dealt - self.folded
                or {s for s, m in self.modes.items() if m == 2} != {p}):
            raise ValueError("unverified_turn")
        active = self.dealt - self.folded
        if len(active) < 2 or any(not self.modes.get(s) for s in active):
            raise ValueError("unknown_opponents")
        if len(set(self.hole + self.board)) != 2 + len(self.board):
            raise ValueError("duplicate_card")
        if not self.board and (sum(self.bets.values()) < 150 or max(self.bets.values()) < 100):
            raise ValueError("missing_blinds")
        paid = self.bets.get(p, 0)
        price = max(self.bets.values(), default=0) - paid
        stack = self.stacks.get(p)
        if price and stack is None:
            raise ValueError("unknown_stack")
        # A price above the remaining stack is a legal short all-in call.
        # The effective call is capped at the hero's verified remaining stack.
        if price and stack is not None:
            price = min(price, stack)
        position_index = None
        if self.dealer is not None:
            if self.board:
                order = [(self.dealer + offset) % 5 for offset in (1, 2, 3, 4, 0)]
            else:
                order = [(self.dealer + offset) % 5 for offset in (3, 4, 0, 1, 2)]
            active_order = [s for s in order if s in active]
            position_index = active_order.index(p)
        return dict(hero=self.hole, board=self.board, opponents=len(active)-1,
                    pot_cents=self.pot+sum(self.bets.values()), call_cents=price,
                    paid=paid, stack=stack, seat=p, bounds=self.rs,
                    dealer_seat=self.dealer, position=position_index,
                    players=len(active))
