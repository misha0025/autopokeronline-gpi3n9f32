import unittest
from unittest.mock import patch
from poker_engine.math import Equity
from poker_engine.strategy_v2 import decide


class LiveStrategyTests(unittest.TestCase):
    @patch("poker_engine.strategy_v2.equity", return_value=Equity(.60, 60, 0, 100))
    def test_wider_preflop_open(self, _):
        result = decide("AsKd", (), 1, 150, 0, 200, 2000, trials=100,
                        position=4, players=5)
        self.assertEqual(result.action, "raise")
        self.assertEqual(result.amount, 200)

    @patch("poker_engine.strategy_v2.equity", return_value=Equity(.54, 54, 0, 100))
    def test_marginal_button_open_is_more_aggressive(self, _):
        result = decide("AsKd", (), 1, 150, 0, 200, 2000, trials=100,
                        position=4, players=5)
        self.assertEqual(result.action, "raise")

    @patch("poker_engine.strategy_v2.equity", return_value=Equity(.46, 46, 0, 100))
    def test_marginal_limped_pot_raises_in_free_play(self, _):
        result = decide("Kc3h", (), 4, 500, 0, 200, 2000, trials=100,
                        position=4, players=5,
                        range_fractions=[.72, .72, .72, .72])
        self.assertEqual(result.action, "raise")

    @patch("poker_engine.strategy_v2.equity", return_value=Equity(.30, 30, 0, 100))
    def test_weak_preflop_hand_checks(self, _):
        result = decide("7c2d", (), 1, 150, 0, 200, 2000, trials=100)
        self.assertEqual(result.action, "check")

    @patch("poker_engine.strategy_v2.equity", side_effect=[
        Equity(.72, 72, 0, 100), Equity(.67, 67, 0, 100)
    ])
    def test_postflop_value_raise(self, _):
        result = decide("AsKd", "Ah7c2d", 1, 300, 0, 200, 2000, trials=100)
        self.assertEqual(result.action, "raise")

    @patch("poker_engine.strategy_v2.equity", return_value=Equity(.32, 32, 0, 100))
    def test_call_near_pot_odds(self, _):
        result = decide("AsKd", "Ah7c2d", 1, 700, 300, None, None, trials=100)
        self.assertEqual(result.action, "call")

    @patch("poker_engine.strategy_v2.equity", return_value=Equity(.35, 35, 0, 100))
    def test_loose_pool_calls_marginal_jam_at_favorable_price(self, _):
        result = decide("AsKd", "Ah7c2d", 1, 1000, 500, None, None,
                        trials=100, range_fractions=[.95])
        self.assertEqual(result.action, "call")

    @patch("poker_engine.strategy_v2.equity", return_value=Equity(.29, 29, 0, 100))
    def test_fold_below_pot_odds(self, _):
        result = decide("AsKd", "Ah7c2d", 1, 700, 300, None, None, trials=100)
        self.assertEqual(result.action, "fold")

    @patch("poker_engine.strategy_v2.equity", side_effect=[
        Equity(.31, 31, 0, 100), Equity(.34, 68, 0, 200)
    ])
    def test_refines_estimate_near_call_boundary(self, estimate):
        result = decide("AsKd", "Ah7c2d", 1, 700, 300, None, None, trials=100)
        self.assertEqual(result.action, "call")
        self.assertEqual(estimate.call_count, 2)


if __name__ == "__main__":
    unittest.main()
