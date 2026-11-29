"""EET safety (audit C3, H4): a resend is the same message as the first attempt, with only a new header."""
import os
import re
import sys
import uuid
from datetime import datetime
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import services.eet_resend_daemon as eet_daemon
from database import SessionLocal
from models import EetAuditLogModel, SaleItemModel, SaleModel, StoreConfigModel
from services.eet_service import eet_amount, eet_dat_trzby
from tests.temp_db import TempDbTestCase

PLAYGROUND_CERT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "certs", "CA_EET-Playground-CZ00000019.p12")
)
PLAYGROUND_PWD = "aaaa1111"

POK_RESPONSE = (
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
    '<soapenv:Body><eet:Odpoved xmlns:eet="http://fs.gov.cz/eet/schema/v4">'
    '<eet:Hlavicka uuid_zpravy="x"/>'
    '<eet:Potvrzeni pok="11111111-2222-4333-8444-555555555555-ff" test="true"/>'
    "</eet:Odpoved></soapenv:Body></soapenv:Envelope>"
)


def _ok_response():
    res = MagicMock()
    res.status_code = 200
    res.text = POK_RESPONSE
    return res


def _cash_payload(sale_id):
    """A 3.50 cash sale paid as 4 (cash_rounding +0.50)."""
    return {
        "id": sale_id,
        "receiptNumber": "",
        "timestamp": "2026-11-29T10:00:00.000Z",
        "totalAmount": 4.0,
        "cartDiscountPercent": 0.0,
        "paymentMethod": "cash",
        "tenderedAmount": 4.0,
        "changeDue": 0.0,
        "taxSummary": {"21": {"rate": 21, "net": 2.89, "tax": 0.61, "gross": 3.5}},
        "items": [{"id": "i1", "name": "Roll", "price": 3.5, "quantity": 1, "vat": 21, "discount_percent": 0.0}],
    }


def _attrs(mock_post, call_index):
    xml = mock_post.call_args_list[call_index].kwargs["data"].decode("utf-8")
    return {k: re.search(rf'\b{k}="([^"]*)"', xml).group(1) for k in ("dat_trzby", "celk_trzba", "prvni_zaslani")}


class TestHelpers(TempDbTestCase):
    def test_eet_amount_includes_cash_rounding(self):
        self.assertEqual(eet_amount(3.5, 0.5), 4.0)
        self.assertEqual(eet_amount(-3.5, -0.5), -4.0)
        self.assertEqual(eet_amount(10, None), 10.0)

    def test_eet_dat_trzby_naive_is_utc_and_aware_is_converted(self):
        self.assertEqual(eet_dat_trzby(datetime(2026, 11, 29, 10, 0, 5)), "2026-11-29T10:00:05Z")
        aware = datetime.fromisoformat("2026-11-29T11:00:05+01:00")
        self.assertEqual(eet_dat_trzby(aware), "2026-11-29T10:00:05Z")


class TestIdenticalResend(TempDbTestCase):
    def setUp(self):
        if not os.path.exists(PLAYGROUND_CERT):
            self.skipTest("Playground certificate not present")
        db = SessionLocal()
        try:
            db.query(EetAuditLogModel).delete()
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
            return db.query(SaleModel).filter(SaleModel.id == sale_id).one()
        finally:
            db.close()

    def _set_cert(self, path):
        db = SessionLocal()
        try:
            db.query(StoreConfigModel).first().eet_cert_path = path
            db.commit()
        finally:
            db.close()

    @patch("services.eet_soap.requests.post")
    def test_resend_repeats_first_attempt_with_prvni_zaslani_false(self, mock_post):
        mock_post.side_effect = ConnectionError("Network unreachable")
        sale_id = f"c3-{uuid.uuid4().hex[:8]}"
        res = self.client.post("/api/v1/sales/", json=_cash_payload(sale_id))
        self.assertEqual(res.status_code, 201, res.text)
        row = self._sale(sale_id)
        self.assertEqual(row.eet_status, "OFFLINE_PENDING")
        self.assertEqual(row.eet_retry_count, 1)
        first_pkp = row.pkp_code

        mock_post.side_effect = None
        mock_post.return_value = _ok_response()
        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 1)

        first, resend = _attrs(mock_post, 0), _attrs(mock_post, 1)
        self.assertEqual(first["celk_trzba"], "4.00")
        self.assertEqual(first["dat_trzby"], "2026-11-29T10:00:00Z")
        self.assertEqual(resend["celk_trzba"], first["celk_trzba"])
        self.assertEqual(resend["dat_trzby"], first["dat_trzby"])
        self.assertEqual(first["prvni_zaslani"], "true")
        self.assertEqual(resend["prvni_zaslani"], "false")

        row = self._sale(sale_id)
        self.assertEqual(row.eet_status, "EVD_OK")
        self.assertEqual(row.fik_code, "11111111-2222-4333-8444-555555555555-ff")
        self.assertEqual(row.pkp_code, first_pkp)
        self.assertEqual(row.eet_retry_count, 2)

    @patch("services.eet_soap.requests.post")
    def test_cert_refusals_do_not_count_as_attempts(self, mock_post):
        self._set_cert("")
        sale_id = f"c3-{uuid.uuid4().hex[:8]}"
        self.assertEqual(self.client.post("/api/v1/sales/", json=_cash_payload(sale_id)).status_code, 201)
        self.assertEqual(self._sale(sale_id).eet_retry_count, 0)

        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 0)
        mock_post.assert_not_called()
        self.assertEqual(self._sale(sale_id).eet_retry_count, 0)

        self._set_cert(PLAYGROUND_CERT)
        mock_post.return_value = _ok_response()
        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 1)
        sent = _attrs(mock_post, 0)
        self.assertEqual(sent["prvni_zaslani"], "true")
        self.assertEqual(sent["celk_trzba"], "4.00")
        row = self._sale(sale_id)
        self.assertEqual(row.eet_retry_count, 1)
        self.assertTrue(row.pkp_code)
        self.assertTrue(row.bkp_code)

    def test_eet_disabled_counts_no_attempt(self):
        db = SessionLocal()
        try:
            db.query(StoreConfigModel).first().eet_enabled = False
            db.commit()
        finally:
            db.close()
        sale_id = f"c3-{uuid.uuid4().hex[:8]}"
        self.assertEqual(self.client.post("/api/v1/sales/", json=_cash_payload(sale_id)).status_code, 201)
        self.assertEqual(self._sale(sale_id).eet_retry_count, 0)


class TestProcessQueueUsesDaemon(TempDbTestCase):
    def setUp(self):
        db = SessionLocal()
        try:
            db.query(EetAuditLogModel).delete()
            db.query(SaleModel).delete()
            db.query(StoreConfigModel).delete()
            db.add(StoreConfigModel(id=1, dic="CZ00000019", eet_enabled=True))
            for i in range(1, 4):
                db.add(SaleModel(
                    id=f"q-{i}", receipt_number=f"2026-00030{i}", timestamp=datetime(2026, 11, 29, 10, i),
                    total_amount=3.5, cash_rounding=0.5, payment_method="cash", tax_summary={},
                    eet_status="OFFLINE_PENDING", is_sent_to_eet=False, eet_retry_count=1,
                ))
            db.commit()
        finally:
            db.close()

    @patch("services.eet_resend_daemon.eet_service.sign_and_submit_sale")
    def test_failure_in_the_middle_commits_earlier_successes(self, mock_submit):
        mock_submit.side_effect = [
            {"eet_status": "EVD_OK", "fik": "FIK-1", "pkp": "PKP-1", "bkp": "BKP-1"},
            RuntimeError("boom"),
            {"eet_status": "EVD_OK", "fik": "FIK-3", "pkp": "PKP-3", "bkp": "BKP-3"},
        ]
        res = self.client.post("/api/v1/eet/process-queue")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["status"], "SUCCESS")
        self.assertEqual(res.json()["processed_count"], 2)

        # Built from the stored fields, as a repeat send
        sale_data = mock_submit.call_args_list[0].args[0]
        self.assertEqual(sale_data["totalAmount"], 4.0)
        self.assertEqual(mock_submit.call_args_list[0].kwargs["prvni_zaslani"], False)

        db = SessionLocal()
        try:
            by_id = {s.id: s for s in db.query(SaleModel).all()}
            self.assertEqual(by_id["q-1"].eet_status, "EVD_OK")
            self.assertEqual(by_id["q-1"].pkp_code, "PKP-1")
            self.assertEqual(by_id["q-2"].eet_status, "OFFLINE_PENDING")
            self.assertEqual(by_id["q-3"].fik_code, "FIK-3")
        finally:
            db.close()


if __name__ == "__main__":
    import unittest
    unittest.main()
