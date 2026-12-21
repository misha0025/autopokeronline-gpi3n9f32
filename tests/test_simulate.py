import unittest
from poker_engine.simulate import play_hand


class SimulationTests(unittest.TestCase):
    def test_reproducible(self):
        for opponent in ("calling", "aggressive", "random"):
            self.assertEqual(play_hand(42, 0, opponent, 10),
                             play_hand(42, 0, opponent, 10))

    def test_stack_bounds(self):
        for seed in range(10):
            result = play_hand(seed, seed % 2, "aggressive", 10)
            self.assertLessEqual(abs(result), 200)
