"""EET queue (audit H2, H3, #0020): rejections leave the queue, temporary failures stay, one sender at a time."""
import os
import re
import sys
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import services.eet_resend_daemon as eet_daemon
from database import SessionLocal
from models import EetAuditLogModel, SaleModel, StoreConfigModel
from services.eet_crypto import EETCryptoManager
from services.eet_soap import EETSoapClient
from tests.temp_db import TempDbTestCase

PLAYGROUND_CERT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "certs", "CA_EET-Playground-CZ00000019.p12")
)
PLAYGROUND_PWD = "aaaa1111"

ENVELOPE = (
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
    "<soapenv:Body>{}</soapenv:Body></soapenv:Envelope>"
)
ODPOVED = '<eet:Odpoved xmlns:eet="http://fs.gov.cz/eet/schema/v4"><eet:Hlavicka uuid_zpravy="x"/>{}</eet:Odpoved>'
REJECTED = ENVELOPE.format(ODPOVED.format('<eet:Chyba kod="4" test="true">Neplatny podpis SOAP zpravy</eet:Chyba>'))
TEMPORARY = ENVELOPE.format(ODPOVED.format('<eet:Chyba kod="-1" test="true">Docasna technicka chyba</eet:Chyba>'))
FAULT = ENVELOPE.format(
    "<soapenv:Fault><faultcode>soapenv:Server</faultcode><faultstring>Internal error</faultstring></soapenv:Fault>"
)
POK = ENVELOPE.format(ODPOVED.format('<eet:Potvrzeni pok="11111111-2222-4333-8444-555555555555-ff" test="true"/>'))


def _response(text, status=200):
    res = MagicMock()
    res.status_code = status
    res.text = text
    return res


def _sale(sale_id, minute, status="OFFLINE_PENDING", **extra):
    return SaleModel(
        id=sale_id, receipt_number=f"2026-0004{minute:02d}", timestamp=datetime(2026, 11, 29, 10, minute),
        total_amount=121.0, cash_rounding=0.0, payment_method="card", tax_summary={},
        eet_status=status, is_sent_to_eet=False, eet_retry_count=1, **extra,
    )


class TestSoapFailureClass(unittest.TestCase):
    """Only kod > 0 is a rejection. A temporary error, a parse error and a Fault are retried."""

    @classmethod
    def setUpClass(cls):
        mgr = EETCryptoManager(PLAYGROUND_CERT, PLAYGROUND_PWD)
        cls.key, cls.cert = mgr.private_key, mgr.certificate

    def _send(self, text):
        with patch("services.eet_soap.requests.post", return_value=_response(text)):
            return EETSoapClient(environment="playground").send_sale_to_eet(
                eic_popl="CZ00000019", id_jednotky="11", id_pokl="1", porad_cis="2026-000001",
                dat_trzby="2026-09-12T10:00:00Z", celk_trzba=100.0, pkp="P", bkp="B",
                private_key=self.key, certificate=self.cert,
            )

    def test_rejection_is_terminal_error(self):
        res = self._send(REJECTED)
        self.assertEqual(res["status"], "ERROR")
        self.assertIn("Chyba 4", res["error"])

    def test_temporary_parse_error_and_fault_stay_pending(self):
        for text, expected in ((TEMPORARY, "Chyba -1"), ("<not xml", "XML"), (FAULT, "Internal error")):
            with self.subTest(expected=expected):
                res = self._send(text)
                self.assertEqual(res["status"], "OFFLINE_PENDING")
                self.assertIsNone(res["fik"])
                self.assertIn(expected, res["error"])

    def test_parse_response_reports_kod(self):
        parsed = EETSoapClient().parse_response(REJECTED)
        self.assertEqual(parsed["kod"], 4)
        self.assertIsNone(parsed["parse_error"])


class QueueCase(TempDbTestCase):
    def setUp(self):
        db = SessionLocal()
        try:
            db.query(EetAuditLogModel).delete()
            db.query(SaleModel).delete()
            db.query(StoreConfigModel).delete()
            db.add(StoreConfigModel(id=1, dic="CZ00000019", id_provozovny="11", id_pokl="1", eet_enabled=True))
            db.commit()
        finally:
            db.close()

    def _add(self, *sales):
        db = SessionLocal()
        try:
            db.add_all(sales)
            db.commit()
        finally:
            db.close()

    def _rows(self):
        db = SessionLocal()
        try:
            return {s.id: s for s in db.query(SaleModel).all()}
        finally:
            db.close()


class TestRejectedSalesLeaveQueue(QueueCase):
    @patch("services.eet_resend_daemon.eet_service.sign_and_submit_sale")
    def test_three_rejections_do_not_block_newer_sales(self, mock_submit):
        self._add(*(_sale(f"r-{i}", i) for i in range(1, 4)), _sale("good", 10))
        rejected = {"eet_status": "ERROR", "fik": None, "bkp": "B", "pkp": "P", "error": "Chyba 4: podpis"}
        mock_submit.side_effect = [rejected, rejected, rejected,
                                   {"eet_status": "EVD_OK", "fik": "FIK-G", "bkp": "B", "pkp": "P"}]

        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 1)

        rows = self._rows()
        self.assertEqual(rows["good"].eet_status, "EVD_OK")
        for i in range(1, 4):
            self.assertEqual(rows[f"r-{i}"].eet_status, "ERROR")
            self.assertFalse(rows[f"r-{i}"].is_sent_to_eet)

        # The rejected rows are out of the queue: the next cycle sends nothing
        mock_submit.reset_mock()
        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 0)
        mock_submit.assert_not_called()

    @patch("services.eet_resend_daemon.eet_service.sign_and_submit_sale")
    def test_pending_result_keeps_row_queued(self, mock_submit):
        self._add(_sale("p-1", 1))
        mock_submit.return_value = {"eet_status": "OFFLINE_PENDING", "fik": None, "error": "Chyba -1"}
        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 0)
        self.assertEqual(self._rows()["p-1"].eet_status, "OFFLINE_PENDING")

    @patch("services.eet_resend_daemon.eet_service.sign_and_submit_sale")
    def test_include_rejected_requeues_error_rows(self, mock_submit):
        self._add(_sale("e-1", 1, status="ERROR"))
        mock_submit.return_value = {"eet_status": "EVD_OK", "fik": "FIK-E", "bkp": "B", "pkp": "P"}

        res = self.client.post("/api/v1/eet/force-resend")
        self.assertEqual(res.json()["processed_count"], 0)
        mock_submit.assert_not_called()

        res = self.client.post("/api/v1/eet/force-resend?include_rejected=true")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["processed_count"], 1)
        self.assertEqual(mock_submit.call_args.kwargs["prvni_zaslani"], False)
        self.assertEqual(self._rows()["e-1"].eet_status, "EVD_OK")

    def test_status_counts_pending_and_rejected_apart(self):
        self._add(_sale("p-1", 1), _sale("e-1", 2, status="ERROR"), _sale("e-2", 3, status="ERROR"))
        body = self.client.get("/api/v1/eet/status").json()
        self.assertEqual(body["pending_offline_sales"], 1)
        self.assertEqual(body["rejected_sales"], 2)

    def test_offline_queue_shows_the_eet_message(self):
        self._add(_sale("e-1", 1, status="ERROR"))
        db = SessionLocal()
        try:
            db.add(EetAuditLogModel(sale_id="e-1", action="RETRY_SEND", status="ERROR", error_message="Chyba 4: podpis"))
            db.commit()
        finally:
            db.close()
        sales = self.client.get("/api/v1/eet/offline-queue").json()["sales"]
        self.assertEqual(sales[0]["eet_error"], "Chyba 4: podpis")


class TestCertRefusalsDoNotBlock(QueueCase):
    @patch("services.eet_resend_daemon.eet_service.sign_and_submit_sale")
    def test_cert_refused_sales_do_not_stop_the_batch(self, mock_submit):
        self._add(*(_sale(f"old-{i}", i) for i in range(1, 4)), _sale("new", 10))
        refused = {"eet_status": "OFFLINE_PENDING", "fik": None, "error": "CERT: subject does not match DIC"}
        mock_submit.side_effect = [refused, refused, refused,
                                   {"eet_status": "EVD_OK", "fik": "FIK-N", "bkp": "B", "pkp": "P"}]
        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 1)
        rows = self._rows()
        self.assertEqual(rows["new"].eet_status, "EVD_OK")
        self.assertEqual(rows["old-1"].eet_status, "OFFLINE_PENDING")


class TestRefusedSalesDoNotStarveTheQueue(QueueCase):
    """Issue #0023: more refused sales than one batch must not hide a newer sale."""

    @patch("services.eet_resend_daemon.eet_service.sign_and_submit_sale")
    def test_newer_sale_is_sent_behind_a_full_batch_of_refused_sales(self, mock_submit):
        self._add(*(_sale(f"old-{i}", i) for i in range(1, 26)), _sale("new", 30))
        refused = {"eet_status": "OFFLINE_PENDING", "fik": None, "error": "CERT: subject does not match DIC"}
        sent = {"eet_status": "EVD_OK", "fik": "FIK-N", "bkp": "B", "pkp": "P"}
        mock_submit.side_effect = lambda sale_data, *a, **kw: sent if sale_data["receiptNumber"].endswith("30") else refused
        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 1)
        self.assertEqual(self._rows()["new"].eet_status, "EVD_OK")
        self.assertEqual(mock_submit.call_count, 26)

    @patch("services.eet_resend_daemon.eet_service.sign_and_submit_sale")
    def test_a_repeated_refusal_adds_no_new_audit_row(self, mock_submit):
        self._add(_sale("old", 1))
        mock_submit.return_value = {"eet_status": "OFFLINE_PENDING", "fik": None, "error": "CERT: expired"}
        eet_daemon.resend_pending_offline_sales()
        eet_daemon.resend_pending_offline_sales()
        db = SessionLocal()
        try:
            self.assertEqual(db.query(EetAuditLogModel).filter_by(sale_id="old", action="RETRY_SEND").count(), 1)
        finally:
            db.close()

    @patch("services.eet_resend_daemon.eet_service.sign_and_submit_sale")
    def test_a_new_refusal_reason_is_recorded(self, mock_submit):
        self._add(_sale("old", 1))
        mock_submit.return_value = {"eet_status": "OFFLINE_PENDING", "fik": None, "error": "CERT: expired"}
        eet_daemon.resend_pending_offline_sales()
        mock_submit.return_value = {"eet_status": "OFFLINE_PENDING", "fik": None, "error": "CONFIG: bad id"}
        eet_daemon.resend_pending_offline_sales()
        db = SessionLocal()
        try:
            self.assertEqual(db.query(EetAuditLogModel).filter_by(sale_id="old", action="RETRY_SEND").count(), 2)
        finally:
            db.close()


class TestFirstSendRejection(QueueCase):
    @patch("services.eet_soap.requests.post", return_value=_response(REJECTED))
    def test_first_send_rejection_is_listed_with_the_eet_message(self, _post):
        from tests.test_eet_resend import _cash_payload
        db = SessionLocal()
        try:
            cfg = db.query(StoreConfigModel).first()
            cfg.eet_cert_path = PLAYGROUND_CERT
            cfg.set_encrypted_cert_password(PLAYGROUND_PWD)
            db.commit()
        finally:
            db.close()

        res = self.client.post("/api/v1/sales/", json=_cash_payload("rej-1"))
        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(self._rows()["rej-1"].eet_status, "ERROR")

        sales = self.client.get("/api/v1/eet/offline-queue").json()["sales"]
        self.assertEqual([s["id"] for s in sales], ["rej-1"])
        self.assertIn("Chyba 4", sales[0]["eet_error"])


class TestSingleSender(QueueCase):
    @patch("services.eet_resend_daemon.eet_service.sign_and_submit_sale")
    def test_second_sender_returns_busy_and_sends_nothing(self, mock_submit):
        self._add(_sale("p-1", 1))
        self.assertTrue(eet_daemon._send_lock.acquire(blocking=False))
        try:
            self.assertIsNone(eet_daemon.resend_pending_offline_sales())
            for path in ("/api/v1/eet/process-queue", "/api/v1/eet/force-resend"):
                body = self.client.post(path).json()
                self.assertEqual(body["status"], "BUSY", path)
                self.assertEqual(body["processed_count"], 0, path)
        finally:
            eet_daemon._send_lock.release()
        mock_submit.assert_not_called()

        mock_submit.return_value = {"eet_status": "EVD_OK", "fik": "FIK-1", "bkp": "B", "pkp": "P"}
        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 1)


class TestResendUsesStoredIdentity(QueueCase):
    @patch("services.eet_soap.requests.post", return_value=_response(POK))
    def test_config_change_after_first_send_does_not_change_the_message(self, mock_post):
        self._add(_sale("id-1", 1, eic_popl="CZ00000019", id_provozovny="22", id_pokl="KASA-7"))
        db = SessionLocal()
        try:
            cfg = db.query(StoreConfigModel).first()
            cfg.dic, cfg.id_provozovny, cfg.id_pokl = "CZ27082440", "11", "1"
            cfg.eet_cert_path = PLAYGROUND_CERT
            cfg.set_encrypted_cert_password(PLAYGROUND_PWD)
            db.commit()
        finally:
            db.close()

        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 1)

        xml = mock_post.call_args.kwargs["data"].decode("utf-8")
        attrs = {k: re.search(rf'\b{k}="([^"]*)"', xml).group(1) for k in ("eic_popl", "id_jednotky", "id_pokl")}
        self.assertEqual(attrs, {"eic_popl": "CZ00000019", "id_jednotky": "22", "id_pokl": "KASA-7"})


if __name__ == "__main__":
    unittest.main()
