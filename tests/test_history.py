import unittest
from poker_engine.history import Event, HistoryModels, parse_history


class HistoryTests(unittest.TestCase):
    def test_parse_public_actions(self):
        rows = [{"text": t, "confidence": 1, "x": .1, "y": i / 10}
                for i, t in enumerate(["Dealer - Alice", "Blind 1 - Bob", "Call 1 - Bob",
                                       "Table As 2d 3h", "Raise 4 - Alice"])]
        self.assertEqual([e.kind for e in parse_history(rows)], ["dealer", "call", "table", "raise"])

    def test_overlap_does_not_double_count(self):
        m = HistoryModels()
        events = [Event("dealer", "Alice"), Event("call", "Bob"), Event("table"),
                  Event("raise", "Alice")]
        self.assertTrue(m.update(events))
        self.assertTrue(m.update(events))
        self.assertEqual(m.models["Alice"].raises, 1)
        self.assertEqual(m.street, 1)
        self.assertFalse(m.update([Event("check", "Bob")]))
        with self.assertRaises(ValueError):
            m.fractions(["Bob"], 1)
