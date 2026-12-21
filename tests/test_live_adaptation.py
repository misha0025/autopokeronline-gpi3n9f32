import unittest
from poker_engine.wire import Table
from poker_engine.pilot import Pilot
from poker_engine.opponents import OpponentModel


class LiveAdaptationTests(unittest.TestCase):
    def make_table(self):
        t = Table()
        t.update(1.0, "game", {"bet": 100, "players": 5, "type": 1, "limits": 3, "id": 7})
        t.update(1.1, "authorized", {"id": 99})
        t.update(1.2, "player_pos", {"p": 2})
        for seat in range(5):
            t.update(1.3, "p", {"p": seat, "user": {"id": 99 if seat == 2 else 100 + seat}})
        items = []
        for seat in range(5):
            items.extend([[seat, seat * 2], [seat, seat * 2 + 1]])
        t.update(1.4, "order", {"items": items})
        # Turn numbering is cumulative across hands, not reset by order.
        t.turn = 7
        t.update(1.5, "chip", {"p": 1, "c": 50, "b": 5950})
        t.update(1.6, "chip", {"p": 2, "c": 100, "b": 5900})
        t.update(1.7, "mode", {"0": 1, "1": 1, "2": 2, "3": 1, "4": 1})
        return t

    def test_blinds_derive_button_and_preflop_position(self):
        t = self.make_table()
        self.assertEqual(t.blinds, {50: 1, 100: 2})
        self.assertEqual(t.dealer, 0)
        state = t.state()
        self.assertEqual(state["dealer_seat"], 0)
        # Preflop order: UTG, CO, BTN, SB, BB.
        self.assertEqual(state["position"], 4)
        self.assertEqual(state["players"], 5)

    def test_open_lobby_player_change_resets_seat_read_and_mode_baseline(self):
        rows = []
        pilot = Pilot(lambda *a, **k: rows.append((a, k)), 10000, 10000, replay=True)
        pilot.table = self.make_table()
        pilot.opponent_models[1] = OpponentModel()
        pilot.observed_opponent_modes[1] = 6

        pilot.event(2.0, "p", {"p": 1, "user": {"id": 777}})

        self.assertNotIn(1, pilot.opponent_models)
        self.assertNotIn(1, pilot.observed_opponent_modes)

    def test_public_mode_actions_update_opponent_model_once(self):
        rows = []
        pilot = Pilot(lambda *a, **k: rows.append((a, k)), 10000, 10000, replay=True)
        pilot.table = self.make_table()
        pilot.attempted = pilot.table.turn
        pilot.event(2.0, "mode", {"1": 6})
        model = pilot.opponent_models[1]
        self.assertEqual(model.raises, 1)
        prior = model.range_fraction(0)
        pilot.event(2.1, "mode", {"1": 6})
        self.assertEqual(model.raises, 1)
        self.assertEqual(model.range_fraction(0), prior)
        pilot.event(2.2, "mode", {"1": 5})
        self.assertEqual(model.raises, 1)
        self.assertEqual(model.actions, 2)


if __name__ == "__main__":
    unittest.main()
