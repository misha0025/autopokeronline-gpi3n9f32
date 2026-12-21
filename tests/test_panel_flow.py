import unittest
from unittest.mock import Mock
from poker_engine.panel_flow import plan_with_panel
from poker_engine.raise_panel import PanelProfile, ExecutionProfile
from poker_engine.strategy_v1 import Decision


class FlowTests(unittest.TestCase):
    def setUp(self):
        panel = PanelProfile((10, 100), (110, 100), (1, 1, 5, 5),
                             (200, 200), (100, 200), (1, 1, 5, 5), "Raise")
        self.profile = ExecutionProfile(panel, (300, 735), (1, 1, 5, 5),
                                        (1, 1, 5, 5), (1, 1, 5, 5))
        self.state = dict(hero=["As", "Ad"], board=[], pot_cents=500,
                          call_cents=100, raise_visible=True)

    def test_raise_uses_verified_bounds(self):
        tap, confirm = Mock(), Mock()
        result = plan_with_panel(self.state, 1, self.profile, 500, lambda: None, tap,
                                 bounds=lambda *_: (200, 1000, 100),
                                 strategy=lambda *a, **k: Decision("raise", 400),
                                 confirm=confirm)
        self.assertEqual(result, ("raise", 300))
        tap.assert_called_once_with(300, 735)
        confirm.assert_called_once()

    def test_budget_falls_back_without_confirm(self):
        tap, confirm = Mock(), Mock()
        choices = iter([Decision("raise", 600), Decision("call")])
        result = plan_with_panel(self.state, 1, self.profile, 200, lambda: None, tap,
                                 bounds=lambda *_: (200, 1000, 100),
                                 strategy=lambda *a, **k: next(choices), confirm=confirm)
        self.assertEqual(result, ("call", 0))
        tap.assert_any_call(*self.profile.panel.cancel)
        confirm.assert_not_called()
