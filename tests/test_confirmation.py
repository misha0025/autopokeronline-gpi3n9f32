import unittest
from unittest.mock import patch

from PIL import Image

from poker_engine.confirmation import MARK_BOX, confirmed, mark_mask


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.before = Image.new("RGB", (360, 800), "white")

    def after(self, name):
        image = self.before.copy()
        image.paste("red", MARK_BOX, mark_mask(name))
        return image

    def test_check_and_fold_require_a_new_matching_mark(self):
        check = self.after("check")
        fold = self.after("fold")
        self.assertTrue(confirmed("check", 0, self.before, check))
        self.assertTrue(confirmed("fold", 0, self.before, fold))
        self.assertFalse(confirmed("fold", 0, self.before, check))
        self.assertFalse(confirmed("check", 0, check, check))
        self.assertFalse(confirmed("check", 0, self.before, self.before))

    @patch("poker_engine.confirmation.read_hero_stack")
    def test_call_requires_matching_debit(self, read):
        check = self.after("check")
        read.side_effect = [5900, 5650, 5900, 5890, ValueError("Uncertain hero stack")]
        self.assertTrue(confirmed("call", 250, self.before, check))
        self.assertFalse(confirmed("call", 250, self.before, check))
        self.assertFalse(confirmed("call", 250, self.before, check))
