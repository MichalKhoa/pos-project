"""Daily summary, cash movement slip and Z report reach a real printer (issue #0026).

Their print body used to sit inside `except Exception: pass` after charcode, so only the
codepage bytes were sent and every call fell through to SIMULATED.
"""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import escpos_helpers  # noqa: F401  (puts backend/ on sys.path)
from escpos.printer import Dummy
from services.escpos_service import ESCPOSPrinterService, decode_escpos_preview

STORE = {"storeName": "Potraviny", "receiptLineDotsA": 36}


def _print(call):
    service = ESCPOSPrinterService("DUMMY")
    printer = Dummy()
    with patch.object(service, "_get_printer_device", return_value=printer):
        result = call(service)
    return result, printer, "\n".join(decode_escpos_preview(printer.output))


class SlipPrintingTests(unittest.TestCase):
    def assert_large_then_normal(self, printer, mode):
        out = printer.output
        large = out.index(b"\x1b!" + bytes([mode]))
        self.assertIn(b"\x1b!\x00", out[large:])  # the size is reset after the large line

    def assert_printed(self, result, printer, text, expected):
        self.assertEqual(result["status"], "PRINTED")
        self.assertIn(expected, text)
        self.assertIn(b"\x1dV", printer.output)               # cut
        self.assertIn(b"\x1b3" + bytes([36]), printer.output)  # calibrated Font A pitch
        self.assertTrue(printer.output.endswith(b"\x1b@"))     # job reset at the end

    def test_daily_summary(self):
        result, printer, text = _print(lambda s: s.print_daily_summary(
            {"totalRevenue": 1234.5, "cashAmount": 1000, "cardAmount": 234.5, "salesCount": 12}, STORE, open_drawer=True))
        self.assert_printed(result, printer, text, "CELKEM: 1 234.50 Kc")
        self.assertIn(b"\x1bp", printer.output)  # drawer pulse
        self.assert_large_then_normal(printer, 0x10)  # CELKEM in double height

    def test_cash_movement_slip(self):
        result, printer, text = _print(lambda s: s.print_cash_movement_slip(
            {"movement_type": "PAYOUT", "amount": 200}, STORE))
        self.assert_printed(result, printer, text, "- 200.00 Kc")
        self.assert_large_then_normal(printer, 0x30)  # amount in double size

    def test_z_report(self):
        result, printer, text = _print(lambda s: s.print_z_report(
            {"shift": {"shift_number": 3, "actual_cash": 990, "expected_cash": 1000, "discrepancy": -10},
             "z_seq": 4, "total_revenue": 1234.5}, STORE, open_drawer=False))
        self.assert_printed(result, printer, text, "Z-Uzaverka c.: 0004")
        self.assert_large_then_normal(printer, 0x20)  # title in double width


class SlipPrintErrorTests(unittest.TestCase):
    def test_printer_error_is_reported(self):
        def boom(*args, **kwargs):
            raise OSError("paper out")
        for call in (
            lambda s: s.print_daily_summary({}, STORE, open_drawer=False),
            lambda s: s.print_cash_movement_slip({"movement_type": "FLOAT_IN", "amount": 1}, STORE),
            lambda s: s.print_z_report({"shift": {}, "z_seq": 1}, STORE, open_drawer=False),
        ):
            service = ESCPOSPrinterService("DUMMY")
            printer = Dummy()
            printer.cut = boom
            with patch.object(service, "_get_printer_device", return_value=printer):
                result = call(service)
            self.assertEqual(result["status"], "ERROR")
            self.assertIn("paper out", result["error"])


if __name__ == "__main__":
    unittest.main()
