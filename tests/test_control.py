import unittest
from unittest.mock import patch
from poker_engine.control import choose_action, verified_action


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.state = {"hero": ["As", "Ad"], "board": [], "pot_cents": 300,
                      "call_cents": 100, "raise_visible": True}

    def test_call_with_multiple_opponents(self):
        state = dict(self.state, pot_cents=3000)
        self.assertEqual(choose_action(state, 4), "call")

    @patch("poker_engine.control.read_frame")
    @patch("poker_engine.control.choose_action", return_value="call")
    def test_call_budget(self, choose, read):
        read.return_value = self.state
        tap, cost, _ = verified_action(None, None, 1, 100)
        self.assertEqual((tap, cost), ((180, 735), 100))
        with self.assertRaises(ValueError):
            verified_action(None, None, 1, 99)

    @patch("poker_engine.control.read_frame")
    def test_changed_screen(self, read):
        read.side_effect = [self.state, dict(self.state, call_cents=200)]
        with self.assertRaises(ValueError):
            verified_action(None, None, 1, 1000)
