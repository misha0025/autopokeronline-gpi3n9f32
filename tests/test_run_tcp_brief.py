import unittest
from tools.run_tcp import brief


class BriefLogTests(unittest.TestCase):
    def test_decision_is_short_but_informative(self):
        line = brief("decision", {
            "hand": 4, "turn": 7, "action": "check",
            "state": {
                "hero": ("Qh", "As"), "board": ("2c", "7d", "Jh"),
                "pot_cents": 300, "call_cents": 0,
            },
        })
        self.assertIn("DECISION H4 T7", line)
        self.assertIn("Qh As", line)
        self.assertIn("CHECK", line)
        self.assertIn("pot 3.00", line)
        self.assertIn("board 2c 7d Jh", line)

    def test_confirmed_and_skip_lines(self):
        self.assertIn("server ack 120ms", brief("confirmed", {
            "turn": 7, "action": "call", "tap_to_event_ms": 120,
        }))
        self.assertIn("panel_or_freshness", brief("skip", {
            "turn": 7, "reason": "panel_or_freshness",
        }))

    def test_irrelevant_events_are_not_printed(self):
        self.assertIsNone(brief("raw_packet", {"payload": "hidden"}))


if __name__ == "__main__":
    unittest.main()
