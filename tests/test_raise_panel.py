import unittest
from poker_engine.raise_panel import PanelProfile, set_and_confirm


class RaisePanelTests(unittest.TestCase):
    def setUp(self):
        self.profile = PanelProfile((10, 100), (110, 100), (1, 1, 5, 5),
                                    (200, 200), (100, 200), (1, 1, 5, 5), "Raise")

    def test_nonlinear_slider_verified_before_confirm(self):
        taps = []
        def tap(x, y):
            taps.append((x, y))
        def shot():
            return taps[-1][0] ** 2 if taps else 100
        set_and_confirm(self.profile, 2500, 100, 12100, 3000, shot, tap, lambda x, _: x)
        self.assertEqual(taps[-1], self.profile.confirm)

    def test_budget_prevents_input(self):
        taps = []
        with self.assertRaises(ValueError):
            set_and_confirm(self.profile, 500, 100, 1000, 499, lambda: 100,
                            lambda *p: taps.append(p), lambda x, _: x)
        self.assertEqual(taps, [])

    def test_unreachable_amount_never_confirms(self):
        taps = []
        with self.assertRaises(ValueError):
            set_and_confirm(self.profile, 501, 100, 1000, 1000, lambda: 100,
                            lambda *p: taps.append(p), lambda x, _: x)
        self.assertNotIn(self.profile.confirm, taps)
