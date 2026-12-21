import unittest
from poker_engine.math import equity, required_equity, call_ev, cards


class MathTests(unittest.TestCase):
    def test_pot_odds(self):
        self.assertAlmostEqual(required_equity(1500, 500), .25)
        self.assertAlmostEqual(call_ev(.3, 1500, 500), 100)

    def test_royal_flush_board_tie(self):
        result = equity("2c3c", "AsKsQsJsTs", opponents=2, trials=20)
        self.assertAlmostEqual(result.share, 1/3)
        self.assertEqual(result.ties, 20)

    def test_locked_win(self):
        result = equity("AsKs", "QsJsTs2d3c", trials=30)
        self.assertEqual(result.share, 1)

    def test_fixed_range(self):
        result = equity("AsKs", "QsJsTs2d3c", ranges=[["AhAd"]], trials=10)
        self.assertEqual(result.wins, 10)

    def test_invalid(self):
        for fn in [lambda: cards("AsAs"), lambda: equity("AsKd", "As2c3c"),
                   lambda: required_equity(0, 0), lambda: call_ev(2, 1, 1)]:
            with self.assertRaises(ValueError):
                fn()

    def test_seed(self):
        self.assertEqual(equity("AsAd", trials=50, seed=4), equity("AsAd", trials=50, seed=4))


if __name__ == "__main__":
    unittest.main()
