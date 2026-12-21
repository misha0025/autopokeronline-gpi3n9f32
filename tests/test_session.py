import tempfile
import unittest
from unittest.mock import patch
from poker_engine.session import run_session
from poker_engine.tracker import HandTracker
from poker_engine.ledger import load_results


class SessionTests(unittest.TestCase):
    @patch("poker_engine.session.play_hand", return_value=2)
    def test_resume_open_hand(self, play):
        with tempfile.TemporaryDirectory() as d:
            args = (d, 3, 10, 2, 2, "calling", 10)
            run_session(*args)
            self.assertEqual(play.call_count, 3)
            run_session(*args)
            self.assertEqual(play.call_count, 3)
            self.assertEqual(len(load_results(HandTracker(d).ledger_path)), 3)

    @patch("poker_engine.session.play_hand", side_effect=[2, RuntimeError("interrupted"), 4])
    def test_replay_interrupted_hand(self, play):
        with tempfile.TemporaryDirectory() as d:
            args = (d, 2, 10, 2, 2, "calling", 10)
            with self.assertRaises(RuntimeError):
                run_session(*args)
            report = run_session(*args)
            self.assertEqual(report["hands"], 2)
            self.assertEqual(report["net_bb"], 3)

    def test_configuration_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            with patch("poker_engine.session.play_hand", return_value=0):
                run_session(d, 1, 10, 2, 2, "calling", 10)
            with self.assertRaises(ValueError):
                run_session(d, 1, 11, 2, 2, "calling", 10)
