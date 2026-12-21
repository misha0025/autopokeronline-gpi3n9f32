import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from poker_engine.reader import HERO_BET_BOX, number, read_blinds, read_hero_stack, read_frame
from poker_engine.seats import active_opponents, STRIPS
from poker_engine.vision import identify


class ReaderTests(unittest.TestCase):
    def test_face_card_rank_with_artwork(self):
        fixture = Path(__file__).with_name("fixtures") / "uncertain-king.png"
        with Image.open(fixture) as card:
            self.assertEqual(identify(card), "Ks")

    def test_amounts(self):
        self.assertEqual(number("0,50"), 50)
        self.assertEqual(number("12"), 1200)
        with self.assertRaises(ValueError):
            number("12x")

    @patch("poker_engine.reader.ocr_crop")
    def test_blinds_header(self, ocr):
        image = Image.new("RGB", (360, 800))
        ocr.return_value = [{"text": "200 - 2K", "confidence": 1},
                            {"text": "5/10", "confidence": 1}]
        self.assertEqual(read_blinds(image), (500, 1000))
        ocr.return_value = [{"text": "0.50/ 1", "confidence": .8}]
        with self.assertRaisesRegex(ValueError, "Uncertain table blinds"):
            read_blinds(image)

    @patch("poker_engine.reader.ocr_crop", return_value=[{"text": "59.50", "confidence": 1}])
    def test_stack(self, _):
        self.assertEqual(read_hero_stack(Image.new("RGB", (360, 800))), 5950)

    @patch("poker_engine.reader.ocr_crop")
    def test_stack_rejects_conflicting_reads(self, ocr):
        ocr.side_effect = [[{"text": "09", "confidence": 1}],
                           [{"text": "60", "confidence": 1}]]
        with self.assertRaisesRegex(ValueError, "Uncertain hero stack"):
            read_hero_stack(Image.new("RGB", (360, 800)))

    @patch("poker_engine.reader.read_cards", return_value=(["As", "Kd"], []))
    @patch("poker_engine.reader.ocr_crop")
    def test_check_screen(self, ocr, _):
        ocr.side_effect = [[{"text": "Pot: 3.50", "confidence": 1}],
                           [{"text": x, "confidence": 1} for x in ("Fold", "Check", "Raise")]]
        self.assertEqual(read_frame(Image.new("RGB", (360, 800)))["call_cents"], 0)

    @patch("poker_engine.reader.read_cards", return_value=(["Kd", "Qh"], ["5c", "7c", "6h", "8d"]))
    @patch("poker_engine.reader.ocr_crop")
    def test_bet_screen(self, ocr, _):
        ocr.side_effect = [[{"text": "Pot: 5", "confidence": 1}],
                           [{"text": x, "confidence": 1} for x in ("Fold", "Check", "Bet")]]
        state = read_frame(Image.new("RGB", (360, 800)))
        self.assertEqual(state["call_cents"], 0)
        self.assertTrue(state["raise_visible"])

    @patch("poker_engine.reader.read_cards", return_value=(["Ks", "Jc"], []))
    @patch("poker_engine.reader.ocr_crop")
    def test_call_price_excludes_posted_blind(self, ocr, _):
        image = Image.new("RGB", (360, 800))
        image.putpixel(HERO_BET_BOX[:2], (255, 255, 255))
        ocr.side_effect = [
            [{"text": "Pot: 1.50", "confidence": 1}],
            [{"text": label, "confidence": 1} for label in ("Fold", "Call", "Raise")]
            + [{"text": "1", "confidence": 1, "x": .49, "y": .8}],
            [{"text": "0.50", "confidence": 1}],
        ]
        state = read_frame(image)
        self.assertEqual(state["call_to_cents"], 100)
        self.assertEqual(state["call_cents"], 50)

    def test_seats(self):
        im = Image.new("RGB", (360, 800), (40, 80, 110))
        draw = ImageDraw.Draw(im)
        draw.rectangle(STRIPS[0], fill=(230, 40, 40))
        draw.rectangle(STRIPS[2], fill=(230, 40, 40))
        self.assertEqual(active_opponents(im), 2)
