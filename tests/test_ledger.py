import tempfile
from pathlib import Path
import unittest
from poker_engine.ledger import HandResult, summarize, append_result, load_results


class LedgerTests(unittest.TestCase):
    def test_rebuy_is_not_profit(self):
        h = HandResult("1", 6000, 8500, 100, 3000)
        self.assertEqual(h.net_bb, -5)
        self.assertEqual(summarize([h])["bb_per_100"], -500)

    def test_duplicate_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "hands.jsonl"
            h = HandResult("1", 100, 200, 100)
            append_result(p, h)
            self.assertEqual(load_results(p), [h])
            with self.assertRaises(ValueError):
                append_result(p, h)

    def test_empty_and_variance(self):
        self.assertIsNone(summarize([])["bb_per_100"])
        result = summarize([HandResult("1", 100, 200, 100), HandResult("2", 200, 100, 100)])
        self.assertEqual(result["bb_per_100"], 0)
        self.assertIsNotNone(result["approximate_95pct_interval"])
