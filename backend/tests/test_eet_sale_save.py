"""EET safety (audit H1): an EET failure never stops a sale from being saved."""
import os
import sys
import uuid
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database import SessionLocal
from models import SaleItemModel, SaleModel, StoreConfigModel
from tests.temp_db import TempDbTestCase

PLAYGROUND_CERT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "certs", "CA_EET-Playground-CZ00000019.p12")
)
PLAYGROUND_PWD = "aaaa1111"


def _payload(sale_id):
    return {
        "id": sale_id,
        "receiptNumber": "",
        "timestamp": "2026-11-29T10:00:00.000Z",
        "totalAmount": 121.0,
        "cartDiscountPercent": 0.0,
        "paymentMethod": "card",
        "tenderedAmount": 121.0,
        "changeDue": 0.0,
        "taxSummary": {"21": {"rate": 21, "net": 100.0, "tax": 21.0, "gross": 121.0}},
        "items": [{"id": "i1", "name": "Test", "price": 121.0, "quantity": 1, "vat": 21, "discount_percent": 0.0}],
    }


class TestSaleSavedWhenEetFails(TempDbTestCase):
    def setUp(self):
        db = SessionLocal()
        try:
            db.query(SaleItemModel).delete()
            db.query(SaleModel).delete()
            db.query(StoreConfigModel).delete()
            cfg = StoreConfigModel(
                id=1, dic="CZ00000019", id_provozovny="11", id_pokl="1", eet_enabled=True,
                eet_mode=0, eet_environment="playground", eet_cert_path=PLAYGROUND_CERT,
            )
            cfg.set_encrypted_cert_password(PLAYGROUND_PWD)
            db.add(cfg)
            db.commit()
        finally:
            db.close()

    def _sale(self, sale_id):
        db = SessionLocal()
        try:
            return db.query(SaleModel).filter(SaleModel.id == sale_id).first()
        finally:
            db.close()

    def _assert_saved_pending(self, res, sale_id):
        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(res.json()["eet_status"], "OFFLINE_PENDING")
        self.assertIsNone(res.json()["fik"])
        row = self._sale(sale_id)
        self.assertIsNotNone(row)
        self.assertEqual(row.eet_status, "OFFLINE_PENDING")
        self.assertIsNone(row.fik_code)
        self.assertFalse(row.is_sent_to_eet)

    @patch("services.eet_soap.requests.post", side_effect=ConnectionError("Network unreachable"))
    def test_network_failure_in_online_mode_saves_pending(self, mock_post):
        if not os.path.exists(PLAYGROUND_CERT):
            self.skipTest("Playground certificate not present")
        sale_id = f"h1-{uuid.uuid4().hex[:8]}"
        self._assert_saved_pending(self.client.post("/api/v1/sales/", json=_payload(sale_id)), sale_id)
        mock_post.assert_called_once()

        # A replay of the same sale is recognised and does not reach EET again
        replay = self.client.post("/api/v1/sales/", json=_payload(sale_id))
        self.assertEqual(replay.json()["status"], "ALREADY_EXISTS")
        mock_post.assert_called_once()

    @patch("routers.sales.eet_service.sign_and_submit_sale", side_effect=RuntimeError("boom"))
    def test_unexpected_exception_saves_pending(self, _submit):
        sale_id = f"h1-{uuid.uuid4().hex[:8]}"
        self._assert_saved_pending(self.client.post("/api/v1/sales/", json=_payload(sale_id)), sale_id)

    def test_missing_dic_saves_pending(self):
        db = SessionLocal()
        try:
            db.query(StoreConfigModel).first().dic = None
            db.commit()
        finally:
            db.close()
        sale_id = f"h1-{uuid.uuid4().hex[:8]}"
        self._assert_saved_pending(self.client.post("/api/v1/sales/", json=_payload(sale_id)), sale_id)

    @patch("routers.sales.eet_service.sign_and_submit_sale")
    def test_is_sent_only_for_evd_ok(self, mock_submit):
        # The router decides is_sent_to_eet from the status, not from what the service claims
        mock_submit.return_value = {"eet_status": "ERROR", "fik": None, "is_sent_to_eet": True}
        sale_id = f"h1-{uuid.uuid4().hex[:8]}"
        self.assertEqual(self.client.post("/api/v1/sales/", json=_payload(sale_id)).status_code, 201)
        self.assertFalse(self._sale(sale_id).is_sent_to_eet)

        mock_submit.return_value = {"eet_status": "EVD_OK", "fik": "F", "pok": "F"}
        sale_id = f"h1-{uuid.uuid4().hex[:8]}"
        self.assertEqual(self.client.post("/api/v1/sales/", json=_payload(sale_id)).status_code, 201)
        self.assertTrue(self._sale(sale_id).is_sent_to_eet)

    def test_eet_disabled_is_not_queued(self):
        db = SessionLocal()
        try:
            db.query(StoreConfigModel).first().eet_enabled = False
            db.commit()
        finally:
            db.close()
        sale_id = f"h1-{uuid.uuid4().hex[:8]}"
        self.assertEqual(self.client.post("/api/v1/sales/", json=_payload(sale_id)).status_code, 201)
        row = self._sale(sale_id)
        self.assertEqual(row.eet_status, "DISABLED")
        self.assertTrue(row.is_sent_to_eet)


if __name__ == "__main__":
    import unittest
    unittest.main()
