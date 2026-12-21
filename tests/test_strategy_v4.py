import unittest
from unittest.mock import patch
from poker_engine.math import Equity
from poker_engine.strategy_v4 import decide


class ValueTests(unittest.TestCase):
    @patch("poker_engine.strategy_v4.equity", return_value=Equity(.2, 0, 0, 10))
    def test_weak_hand_folds(self, _):
        self.assertEqual(decide("AsKd", (), 1, 100, 50, 100, 200).action, "fold")

    @patch("poker_engine.strategy_v4.equity", return_value=Equity(.9, 9, 0, 10))
    def test_value_raise_is_legal(self, _):
        d = decide("AsAd", (), 1, 100, 20, 40, 100)
        self.assertEqual(d.action, "raise")
        self.assertTrue(40 <= d.amount <= 100)
