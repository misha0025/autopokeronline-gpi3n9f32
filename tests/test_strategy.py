import unittest
from unittest.mock import patch
from poker_engine.math import Equity
from poker_engine.strategy import decide, Decision


class StrategyTests(unittest.TestCase):
    def test_fold(self):
        with patch("poker_engine.strategy.equity", return_value=Equity(.1, 0, 0, 1)):
            self.assertEqual(decide("AsKd", (), 1, 100, 50, 100, 200), Decision("fold"))

    def test_check(self):
        with patch("poker_engine.strategy.equity", return_value=Equity(.3, 0, 0, 1)):
            self.assertEqual(decide("AsKd", (), 1, 100, 0, None, None), Decision("check"))

    def test_call(self):
        with patch("poker_engine.strategy.equity", return_value=Equity(.4, 0, 0, 1)):
            self.assertEqual(decide("AsKd", (), 1, 100, 50, None, None), Decision("call"))

    def test_raise_bounds(self):
        with patch("poker_engine.strategy.equity", return_value=Equity(.9, 0, 0, 1)):
            self.assertEqual(decide("AsKd", (), 1, 100, 0, 10, 50), Decision("raise", 10))
            self.assertEqual(decide("AsKd", (), 1, 100, 0, 60, 50), Decision("check"))
