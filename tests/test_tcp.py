import struct
import unittest
from unittest.mock import patch

from poker_engine.pcap import Capture
from poker_engine.pilot import Pilot
from poker_engine.wire import card

HEADER = struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1)


def record(seq, data=b"", flags=16, port=4000):
    frame = bytearray(54)
    frame[12:15] = b"\x08\x00\x45"
    frame[23] = 6
    struct.pack_into("!H", frame, 16, 40+len(data))
    struct.pack_into("!HHI", frame, 34, 14771, port, seq)
    frame[46:48] = bytes([80, flags])
    n = len(frame)+len(data)
    return struct.pack("<IIII", 1, 0, n, n) + frame + data


class CaptureTests(unittest.TestCase):
    def test_fragment_duplicate_old_flow_and_gap(self):
        raw = (HEADER + record(10, flags=18) + record(11, b'mod') +
               record(11, b'mod') + record(14, b'win\n', port=7777) +
               record(14, b'e{"2":2}\ndeal\n') + record(99, b'game_reset\n') +
               record(110, b'win\n'))
        c = Capture()
        events = [event for byte in raw for event in c.feed(bytes([byte]))]
        self.assertEqual([x[1] for x in events], ["connect", "mode", "deal", "disconnect"])
        self.assertEqual(events[1][2], {"2": 2})
        self.assertIsNone(c.flow)

    def test_invalid_line_and_fin(self):
        for packet in [record(11, b'mode{bad}\n'), record(11, flags=17)]:
            events = list(Capture().feed(HEADER+record(10, flags=18)+packet))
            self.assertEqual(events[-1][1], "disconnect")


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        self.p = Pilot(lambda k, **kw: self.rows.append((k, kw)), 300, 200, True)
        self.t = self.p.table
        self.game = dict(bet=100, players=5, limits=3, type=1, id=1)
        self.order = dict(items=[[0, -1], [2, 51], [0, -1], [2, 20]])
        for name, obj in [
            ("authorized", {"id": 8}), ("game", self.game),
            ("player_pos", {"p": 2}), ("p", {"p": 2, "user": {"id": 8}}),
            ("order", self.order), ("chip", dict(p=2, c=50, b=5950)),
            ("chip", dict(p=0, c=100, b=5900)), ("mode", {"0": 8, "2": 8}),
        ]:
            self.p.event(1, name, obj)

    def test_short_all_in_call_is_capped_to_remaining_stack(self):
        self.p.event(2, "chip", dict(p=2, c=50, b=20))
        self.p.event(2, "chip", dict(p=0, c=200, b=5800))
        self.p.event(2, "mode", {"2": 2})
        state = self.t.state()
        self.assertEqual(state["call_cents"], 20)
        self.assertEqual(state["stack"], 20)

    def test_missing_stack_remains_unknown_not_guessed(self):
        self.t.stacks.pop(2, None)
        self.p.event(2, "mode", {"2": 2})
        with self.assertRaisesRegex(ValueError, "unknown_stack"):
            self.t.state()

    def test_cards_and_call(self):
        self.p.event(2, "mode", {"2": 2})
        state = self.t.state()
        self.assertEqual(state["hero"], ("As", "7c"))
        self.assertEqual(state["call_cents"], 50)
        self.p.register(2.1, "call", 50)
        self.p.event(2.2, "chip", dict(p=2, c=100, b=5900))
        self.assertIsNotNone(self.p.pending)
        self.p.event(2.3, "mode", {"2": 5})
        self.assertEqual(self.p.confirmed, 1)
        self.p.event(3, "deal", {})
        self.p.event(3, "table", {"slots": [9, 37, 28]})
        self.p.event(3, "mode", {"0": 1, "2": 2})
        self.assertEqual(self.t.state()["pot_cents"], 200)
        self.assertEqual(self.t.state()["paid"], 0)

    def test_duplicate_turn_timeout(self):
        self.p.event(2, "mode", {"2": 2})
        self.p.register(2.1, "fold", 0)
        self.p.event(2.2, "mode", {"2": 2})
        self.p.tick(5)
        self.p.event(6, "mode", {"2": 3})
        self.assertEqual([k for k, row in self.rows].count("decision"), 1)
        self.assertEqual(self.p.confirmed, 0)
        self.assertIsNone(self.p.pending)
        self.assertIsNone(self.p.plan)

    def test_disconnect_and_boundaries(self):
        for name, obj in (("game_reset", {}), ("game", self.game), ("disconnect", {})):
            self.setUp()
            self.p.event(2, "mode", {"2": 2})
            self.p.register(2.1, "check", 0)
            self.p.event(2.2, name, obj)
            self.assertIsNone(self.p.pending)
            self.assertFalse(self.t.hole or self.t.bets or self.t.turn_at)
            self.assertEqual(self.p.confirmed, 0)

    def test_wrong_debit(self):
        self.p.event(2, "mode", {"2": 2})
        self.p.register(2.1, "raise", 150)
        self.p.event(2.2, "chip", dict(p=2, c=200, b=5950))
        self.p.event(2.3, "mode", {"2": 6})
        self.assertEqual(self.p.confirmed, 0)
        self.assertIsNone(self.p.pending)

    def test_invalid_card_or_mode(self):
        for code in (-1, 52, True, None):
            with self.assertRaises(ValueError):
                card(code)
        self.p.event(2, "mode", {"2": 99})
        self.assertFalse(self.t.ready)
        self.p.event(3, "order", {"items": [[2, -1], [0, -1]]*2})
        self.assertFalse(self.t.ready)

    def test_stale(self):
        self.p.replay = False
        self.p.event(2, "mode", {"2": 2})
        self.assertIsNone(self.p.plan)
        self.assertEqual(self.rows[-1][1]["reason"], "stale_event")

    def test_unseat_keeps_public_board_only(self):
        self.p.event(2, "deal", {})
        self.p.event(2, "table", {"slots": [22, 11, 19]})
        self.p.event(3, "p", {"p": 2, "user": None})
        self.p.event(4, "deal", {})
        self.p.event(4, "t", {"slot": 3, "card": 23})
        self.assertEqual(self.t.board, ("7h", "4s", "6s", "7s"))
        self.assertFalse(self.t.hole)
        self.assertFalse(self.t.ready)
        self.p.event(5, "mode", {"2": 2})
        self.assertIsNone(self.p.plan)

    def test_restore_cannot_authorize_tap(self):
        self.p.event(2, "restore", dict(mode={"2": 2}, table={"slots": [22, 11, 20]},
                                         bank={"c": 900}, chip=[], hand=[]))
        self.p.event(3, "mode", {"2": 2})
        self.assertEqual(self.t.board, ("7h", "4s", "7c"))
        self.assertIsNone(self.p.plan)

    def test_raise_only_min(self):
        self.p.event(2, "order", {"items": [[2, 51], [0, -1], [2, 50], [0, -1]]})
        self.p.event(2, "chip", dict(p=0, c=100, b=5900))
        self.p.event(2, "chip", dict(p=2, c=100, b=5900))
        self.p.event(2, "rs", {"min": 200, "max": 6000, "b": {"Min": 200}})
        self.p.event(2, "mode", {"2": 2, "0": 5})
        self.assertEqual(self.p.plan[2:], ("raise", 100))
        self.p.register(2.5, "raise", 100)
        self.p.event(2.6, "chip", dict(p=2, c=200, b=5800))
        self.p.event(2.7, "mode", {"2": 6})
        self.assertEqual(self.p.confirmed, 1)


    @patch("poker_engine.adb_pilot.ocr_crop")
    def test_min_raise_preset_matches_min_and_slider_amount(self, ocr):
        from PIL import Image
        from poker_engine.adb_pilot import minimum
        screen = Image.new("RGB", (360, 800))
        ocr.side_effect = [
            [dict(text="Min", confidence=.91), dict(text="Cancel", confidence=.95)],
            [dict(text="2", confidence=.90)],
            [dict(text="2", confidence=.92)],
        ]
        self.assertTrue(minimum(screen, 200))
        self.assertEqual([call.args[1] for call in ocr.call_args_list],
                         [(187, 645, 275, 778), (202, 680, 265, 710),
                          (285, 420, 346, 465)])

    @patch("poker_engine.adb_pilot.ocr_crop")
    def test_min_raise_preset_rejects_mismatched_slider_amount(self, ocr):
        from PIL import Image
        from poker_engine.adb_pilot import minimum
        screen = Image.new("RGB", (360, 800))
        ocr.side_effect = [
            [dict(text="Min", confidence=.95), dict(text="Cancel", confidence=.95)],
            [dict(text="2", confidence=.95)],
            [dict(text="3.25", confidence=.95)],
        ]
        self.assertFalse(minimum(screen, 200))

    @patch("poker_engine.adb_pilot.ocr_crop")
    def test_never_tap_preselection(self, ocr):
        from PIL import Image
        from poker_engine.adb_pilot import buttons
        screen = Image.new("RGB", (360, 800))
        ocr.return_value = [dict(text=text, x=x, confidence=1)
                            for x, text in [(.14, "Fold"), (.45, "Call"), (.8, "Raise")]]
        self.assertTrue(buttons(screen, {"call_cents": 50}, "call"))
        # The narrow Fold label may be missed; center action plus right anchor
        # is sufficient, while ambiguous/panel labels remain a hard block.
        ocr.return_value = [dict(text=text, x=x, confidence=conf)
                            for x, text, conf in [(.45, "Check", .82), (.80, "Bet", .80)]]
        self.assertTrue(buttons(screen, {"call_cents": 0}, "check"))
        ocr.return_value = [dict(text="Check", x=.45, confidence=.99)]
        self.assertFalse(buttons(screen, {"call_cents": 0}, "check"))
        ocr.return_value = [dict(text=text, x=x, confidence=1)
                            for x, text in [(.14, "Fold"), (.45, "Call"), (.8, "Raise")]]
        # Call Any is a persistent side option, not evidence that the action
        # row is a modal. Slash labels and Cancel still block physical taps.
        ocr.return_value = [dict(text=text, x=x, confidence=1)
                            for x, text in [(.14, "Fold"), (.45, "Cal"), (.78, "Call Any")]]
        self.assertTrue(buttons(screen, {"call_cents": 50}, "call"))
        ocr.return_value = [dict(text=text, x=x, confidence=1)
                            for x, text in [(.14, "Fold"), (.45, "Chei"), (.78, "Call Any")]]
        self.assertTrue(buttons(screen, {"call_cents": 0}, "check"))
        ocr.return_value = [dict(text="Fold", x=.14, confidence=1),
                            dict(text="Call Any", x=.78, confidence=1)]
        self.assertTrue(buttons(screen, {"call_cents": 50}, "fold"))
        for label in ["Check/Fold", "Cancel"]:
            ocr.return_value = [dict(text=text, x=x, confidence=1)
                                for x, text in [(.14, "Fold"), (.45, "Call"), (.78, label)]]
            self.assertFalse(buttons(screen, {"call_cents": 50}, "call"))
