import unittest
from poker_engine.adb_pilot import wait_for_ui


class WaitForUITests(unittest.TestCase):
    def test_waits_full_half_second_and_drains_events(self):
        now = [0.0]
        sleeps = []
        drains = []
        def clock():
            return now[0]
        def sleep(delay):
            sleeps.append(delay)
            now[0] += delay
        def drain():
            drains.append(now[0])
        self.assertTrue(wait_for_ui("plan", lambda p: True, drain,
                                    clock=clock, sleep=sleep))
        self.assertGreaterEqual(now[0], 0.5)
        self.assertGreaterEqual(len(drains), 20)
        self.assertLessEqual(max(sleeps), 0.02)

    def test_aborts_if_turn_or_plan_becomes_invalid(self):
        now = [0.0]
        def clock():
            return now[0]
        def sleep(delay):
            now[0] += delay
        checks = [True, False]
        def valid(plan):
            return checks.pop(0)
        self.assertFalse(wait_for_ui("plan", valid, lambda: None,
                                     clock=clock, sleep=sleep))
        self.assertLess(now[0], 0.5)


if __name__ == "__main__":
    unittest.main()
