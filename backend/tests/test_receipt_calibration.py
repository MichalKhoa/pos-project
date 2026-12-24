"""Receipt calibration (docs/plans/RECEIPT_CALIBRATION_PLAN.md): line pitch, separator feed, tall items."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from escpos_helpers import print_sale
from escpos.printer import Dummy
from services.escpos_service import (
    LINE_DOTS_FONT_A, LINE_DOTS_FONT_B, clamp_calibration, print_ruler, receipt_separator_dots,
)

STANDARD = {"receiptShowBarcode": False, "receiptFontSize": "standard"}
COMPACT = {"receiptShowBarcode": False, "receiptFontSize": "compact"}


class LinePitchTests(unittest.TestCase):
    def test_defaults_keep_the_code_constants(self):
        _, a = print_sale({}, STANDARD)
        _, b = print_sale({}, COMPACT)
        self.assertIn(b"\x1b3" + bytes([LINE_DOTS_FONT_A]), a.output)
        self.assertIn(b"\x1b3" + bytes([LINE_DOTS_FONT_B]), b.output)

    def test_calibrated_pitch_per_font(self):
        _, a = print_sale({}, {**STANDARD, "receiptLineDotsA": 40})
        _, b = print_sale({}, {**COMPACT, "receiptLineDotsB": 30})
        self.assertIn(b"\x1b3" + bytes([40]), a.output)
        self.assertIn(b"\x1b3" + bytes([30]), b.output)

    def test_out_of_range_is_clamped(self):
        _, a = print_sale({}, {**STANDARD, "receiptLineDotsA": 999})
        self.assertIn(b"\x1b3" + bytes([60]), a.output)
        self.assertEqual(clamp_calibration("receiptLineDotsB", "x", 21), 21)


class RulerPitchTests(unittest.TestCase):
    def test_ruler_uses_the_calibrated_pitch(self):
        printer = Dummy()
        print_ruler(printer, 48, {"receiptLineDotsA": 40, "receiptLineDotsB": 30})
        self.assertIn(b"\x1b3" + bytes([40]), printer.output)
        self.assertIn(b"\x1b3" + bytes([30]), printer.output)


class SeparatorFeedTests(unittest.TestCase):
    def test_unset_dots_use_the_preset(self):
        self.assertEqual(receipt_separator_dots({"receiptSeparatorSpacing": "spacious"}), 16)
        self.assertEqual(receipt_separator_dots({"receiptSeparatorSpacing": "compact", "receiptSeparatorDots": None}), 0)

    def test_dots_override_the_preset(self):
        self.assertEqual(receipt_separator_dots({"receiptSeparatorSpacing": "compact", "receiptSeparatorDots": 25}), 25)
        _, p = print_sale({}, {**STANDARD, "receiptSeparatorDots": 25})
        self.assertIn(b"\x1bJ" + bytes([25]), p.output)


class TallItemTests(unittest.TestCase):
    def test_tall_items_use_double_height(self):
        # ESC ! with bit 4 (double height) and bit 3 (bold items), Font A
        tall_mode = b"\x1b!" + bytes([0x18])
        _, normal = print_sale({}, STANDARD)
        _, tall = print_sale({}, {**STANDARD, "receiptItemTextSize": "tall"})
        self.assertGreater(tall.output.count(tall_mode), normal.output.count(tall_mode))

    def test_tall_rows_get_a_taller_pitch_then_restore_it(self):
        _, tall = print_sale({}, {**STANDARD, "receiptItemTextSize": "tall", "receiptLineDotsA": 30})
        out = tall.output
        item_slice = out[out.index(b"Rohlik") - 20:out.index(b"===")]
        taller = item_slice.index(b"\x1b3" + bytes([30 + 24]))
        self.assertIn(b"\x1b3" + bytes([30]), item_slice[taller:])
        _, normal = print_sale({}, STANDARD)
        normal_slice = normal.output[normal.output.index(b"Rohlik") - 20:normal.output.index(b"===")]
        self.assertNotIn(b"\x1b3" + bytes([LINE_DOTS_FONT_A + 24]), normal_slice)


if __name__ == "__main__":
    unittest.main()
