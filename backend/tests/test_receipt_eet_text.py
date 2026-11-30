"""EET block of the receipt (audit M4): no EET 1.0 wording, a clear note while the sale is unsent."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from escpos_helpers import print_sale, receipt_lines
from test_receipt_text import PragueTimeCase

SALE = {"receiptNumber": "2026-000123", "timestamp": "2026-11-16T14:05:09", "paymentMethod": "cash",
        "totalAmount": 10.0, "items": [{"name": "Rohlik", "price": 10, "quantity": 1, "vat": 12}]}
STORE = {"storeName": "S", "eetEnabled": True}


class ReceiptEetTextTests(PragueTimeCase):
    def _text(self, **fiscal):
        _, printer = print_sale({**SALE, **fiscal}, STORE)
        return "\n".join(receipt_lines(printer))

    def test_unsent_sale_says_waiting_and_keeps_pkp(self):
        text = self._text(pkp="A" * 64, bkp="11111111-22222222-33333333-44444444-55555555")
        self.assertIn("EET: čeká na odeslání", text)
        self.assertIn("PKP:", text)
        self.assertIn("BKP:", text)
        self.assertNotIn("neonline", text)
        self.assertNotIn("režim", text)

    def test_sent_sale_prints_plain_eet_title(self):
        text = self._text(fik="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", bkp="11111111-22222222-33333333-44444444-55555555")
        self.assertIn("EET 2.0", text)
        self.assertIn("FIK:", text)
        self.assertNotIn("režim", text)
        self.assertNotIn("čeká na odeslání", text)


if __name__ == "__main__":
    unittest.main()
