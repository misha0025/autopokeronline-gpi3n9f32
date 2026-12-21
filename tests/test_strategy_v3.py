import unittest
from unittest.mock import patch
from poker_engine.math import Equity
from poker_engine.strategy_v3 import decide


class EVStrategyTests(unittest.TestCase):
    @patch("poker_engine.strategy_v3.equity", return_value=Equity(.01, 0, 0, 1))
    def test_fold(self, _):
        self.assertEqual(decide("AsKd", (), 1, 100, 50, None, None).action, "fold")

    @patch("poker_engine.strategy_v3.equity", return_value=Equity(.99, 1, 0, 1))
    def test_legal_raise(self, _):
        result = decide("AsKd", (), 1, 100, 20, 40, 100, hero_bet=0)
        self.assertEqual(result.action, "raise")
        self.assertTrue(40 <= result.amount <= 100)

    @patch("poker_engine.strategy_v3.equity", return_value=Equity(.01, 0, 0, 1))
    def test_check(self, _):
        self.assertEqual(decide("AsKd", (), 1, 100, 0, None, None).action, "check")
