import unittest
from poker_engine.opponents import OpponentModel


class FreePlayOpponentModelTests(unittest.TestCase):
    def test_unknown_opponent_uses_loose_prior(self):
        model = OpponentModel()
        self.assertAlmostEqual(model.range_fraction(0), .72)

    def test_raise_is_not_assumed_to_mean_premium_hand(self):
        model = OpponentModel()
        model.observe("raise", 0)
        # A single raise retains a wide range in a low-cost free-play pool.
        self.assertGreaterEqual(model.range_fraction(0), .84)

    def test_repeated_raises_widen_range_further(self):
        one = OpponentModel()
        one.observe("raise", 0)
        many = OpponentModel()
        for _ in range(4):
            many.observe("raise", 0)
        self.assertGreater(many.range_fraction(0), one.range_fraction(0))
        self.assertLessEqual(many.range_fraction(0), .98)

    def test_calls_are_wide_and_street_specific(self):
        model = OpponentModel()
        model.observe("call", 1)
        self.assertGreaterEqual(model.range_fraction(1), .70)
        self.assertAlmostEqual(model.range_fraction(0), .72)

    def test_mixed_actions_use_smoothed_street_frequency(self):
        model = OpponentModel()
        model.observe("raise", 0)
        model.observe("call", 0)
        model.observe("fold", 0)
        model.observe("check", 0)
        fraction = model.range_fraction(0)
        self.assertGreater(fraction, .72)
        self.assertLess(fraction, .90)

    def test_observations_on_other_streets_do_not_change_range(self):
        model = OpponentModel()
        baseline = model.range_fraction(0)
        for _ in range(5):
            model.observe("raise", 2)
        self.assertAlmostEqual(model.range_fraction(0), baseline)
        self.assertGreater(model.range_fraction(2), baseline)

    def test_recent_window_adapts_when_regular_changes_style(self):
        model = OpponentModel(window_size=6)
        for _ in range(6):
            model.observe("raise", 0)
        aggressive = model.range_fraction(0)
        for _ in range(6):
            model.observe("call", 0)
        self.assertLess(model.range_fraction(0), aggressive)

    def test_recent_window_is_bounded_per_street(self):
        model = OpponentModel(window_size=3)
        for _ in range(8):
            model.observe("raise", 0)
        self.assertEqual(len(model.recent_actions[0]), 3)
        self.assertGreater(model.range_fraction(0), .85)
        self.assertLessEqual(model.range_fraction(0), .98)


if __name__ == "__main__":
    unittest.main()
