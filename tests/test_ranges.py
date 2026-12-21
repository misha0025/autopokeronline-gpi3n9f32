import unittest
from poker_engine.ranges import top_range, strength
from poker_engine.strategy_v2 import decide


class RangeTests(unittest.TestCase):
    def test_order(self):
        self.assertGreater(strength(("As", "Ad")), strength(("7s", "2d")))
        self.assertTrue(set(top_range(.2)) <= set(top_range(.5)))
        self.assertEqual(len(top_range(1)), 1326)

    def test_multiway(self):
        d = decide("AsAd", "Ac7h2d", 2, 20, 2, 8, 100,
                   trials=30, range_fractions=[.3, .5], players=3)
        self.assertIn(d.action, ("raise", "call", "fold"))
