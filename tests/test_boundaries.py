import tempfile
import unittest
from poker_engine.boundaries import BoundaryMonitor, Observation
from poker_engine.tracker import HandTracker
from poker_engine.ledger import load_results


class BoundaryTests(unittest.TestCase):
    def test_complete_between_stable_idle_frames(self):
        with tempfile.TemporaryDirectory() as d:
            tracker = HandTracker(d)
            m = BoundaryMonitor(tracker, 100)
            m.observe(Observation("idle", 6000), 0)
            m.observe(Observation("idle", 6000), 1)
            m.observe(Observation("active", cards=("As", "Kd")), 2)
            result = m.observe(Observation("idle", 6200), 3)
            self.assertIsNone(result)
            result = m.observe(Observation("idle", 6200), 4)
            self.assertEqual(result.net_bb, 2)
            self.assertEqual(len(load_results(tracker.ledger_path)), 1)

    def test_gap_discards_unverified_hand(self):
        with tempfile.TemporaryDirectory() as d:
            tracker = HandTracker(d)
            m = BoundaryMonitor(tracker, 100, max_gap=3)
            m.observe(Observation("idle", 6000), 0)
            m.observe(Observation("idle", 6000), 1)
            m.observe(Observation("active", cards=("As", "Kd")), 2)
            m.observe(Observation("idle", 7000), 10)
            m.observe(Observation("idle", 7000), 11)
            self.assertIsNone(tracker.current())
            self.assertEqual(load_results(tracker.ledger_path), [])

    def test_changed_cards_without_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            tracker = HandTracker(d)
            m = BoundaryMonitor(tracker, 100)
            for t, obs in enumerate([Observation("idle", 6000), Observation("idle", 6000),
                                     Observation("active", cards=("As", "Kd")),
                                     Observation("active", cards=("2c", "3d")),
                                     Observation("idle", 7000), Observation("idle", 7000)]):
                m.observe(obs, t)
            self.assertEqual(load_results(tracker.ledger_path), [])

    def test_retained_cards_bridge_payout_without_starting_a_hand(self):
        with tempfile.TemporaryDirectory() as d:
            tracker = HandTracker(d)
            monitor = BoundaryMonitor(tracker, 100, max_gap=3)
            idle = Observation("idle", 6000)
            cards = ("As", "Kd")
            retained = Observation("retained", cards=cards)
            for time, obs in enumerate([idle, idle, retained]):
                monitor.observe(obs, time)
            self.assertIsNone(tracker.current())
            monitor.observe(Observation("active", cards=cards), 3)
            for time in (5, 7, 9):
                monitor.observe(retained, time)
            monitor.observe(Observation("idle", 6200), 11)
            result = monitor.observe(Observation("idle", 6200), 12)
            self.assertEqual(result.net_bb, 2)
