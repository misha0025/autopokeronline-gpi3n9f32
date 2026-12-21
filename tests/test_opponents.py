import unittest
from poker_engine.opponents import OpponentModel
from poker_engine.simulate import play_hand


class OpponentTests(unittest.TestCase):
    def test_public_actions_adjust_range(self):
        m = OpponentModel()
        prior = m.range_fraction(0)
        m.observe("raise", 0)
        # A raise in this free-play pool widens the estimated range.
        self.assertGreater(m.range_fraction(0), prior)
        self.assertEqual(m.range_fraction(1), .72)
        with self.assertRaises(ValueError):
            m.observe("hidden_cards", 0)

    def test_v5_reproducible(self):
        self.assertEqual(play_hand(85, 0, "loose", 15, 3, 5),
                         play_hand(85, 0, "loose", 15, 3, 5))

    def test_action_order_matches_engine(self):
        from poker_engine.simulate import action_order
        from pokerkit import Automation, NoLimitTexasHoldem
        for players in range(2, 6):
            state = NoLimitTexasHoldem.create_state(tuple(Automation), True, 0, (1, 2), 2, 200, players)
            order = []
            for _ in range(players):
                order.append(state.actor_index)
                state.check_or_call()
            self.assertEqual(order, action_order(players, 0))
            self.assertEqual(state.actor_index, action_order(players, 1)[0])
