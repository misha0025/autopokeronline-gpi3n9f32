import tempfile
import unittest
from poker_engine.tracker import HandTracker
from poker_engine.ledger import append_result, HandResult, load_results


class TrackerTests(unittest.TestCase):
    def test_resume_and_adjustment(self):
        with tempfile.TemporaryDirectory() as d:
            HandTracker(d).begin("hand-1", 6000, 100)
            HandTracker(d).adjust(2000)
            result = HandTracker(d).finish(7500)
            self.assertEqual(result.net_bb, -5)
            self.assertIsNone(HandTracker(d).current())
            with self.assertRaises(ValueError):
                HandTracker(d).begin("hand-1", 7500, 100)

    def test_recover_after_append(self):
        with tempfile.TemporaryDirectory() as d:
            t = HandTracker(d)
            t.begin("h", 100, 10)
            append_result(t.ledger_path, HandResult("h", 100, 110, 10))
            self.assertEqual(t.finish(110).net_bb, 1)
            self.assertEqual(len(load_results(t.ledger_path)), 1)

    def test_abort_does_not_create_result(self):
        with tempfile.TemporaryDirectory() as d:
            t = HandTracker(d)
            t.begin("h", 100, 10)
            t.abort()
            self.assertEqual(load_results(t.ledger_path), [])
