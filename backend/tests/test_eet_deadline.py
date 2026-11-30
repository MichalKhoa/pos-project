"""EET operator visibility and response safety (audit M3, M5): deadline level, XML entities, warnings."""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import tests.test_eet_queue as q
from database import SessionLocal
from models import EetAuditLogModel, StoreConfigModel
from services.eet_service import deadline_level
from services.eet_soap import EETSoapClient

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


class TestDeadlineLevel(unittest.TestCase):
    def test_levels_by_age_of_the_oldest_sale(self):
        for hours, expected in ((0, "ok"), (23, "ok"), (24, "warn"), (25, "warn"), (43, "warn"),
                                (44, "critical"), (45, "critical"), (60, "critical")):
            with self.subTest(hours=hours):
                self.assertEqual(deadline_level(NOW - timedelta(hours=hours), NOW), expected)

    def test_no_pending_sale_is_ok(self):
        self.assertEqual(deadline_level(None, NOW), "ok")

    def test_naive_time_is_read_as_utc(self):
        self.assertEqual(deadline_level(datetime(2026, 11, 28, 15, 0), NOW), "critical")


class TestStatusDeadline(q.QueueCase):
    def _utc_now(self):
        return datetime.now(timezone.utc).replace(tzinfo=None)

    def test_status_reports_the_oldest_pending_sale(self):
        now = self._utc_now()
        old, new = q._sale("p-old", 1), q._sale("p-new", 2)
        old.timestamp, new.timestamp = now - timedelta(hours=45), now - timedelta(hours=1)
        self._add(old, new)
        body = self.client.get("/api/v1/eet/status").json()
        self.assertEqual(body["deadline_level"], "critical")
        self.assertTrue(body["oldest_pending_at"].startswith((now - timedelta(hours=45)).strftime("%Y-%m-%dT%H:%M")))

    def test_rejected_sales_do_not_count_toward_the_deadline(self):
        sale = q._sale("e-old", 1, status="ERROR")
        sale.timestamp = self._utc_now() - timedelta(hours=50)
        self._add(sale)
        body = self.client.get("/api/v1/eet/status").json()
        self.assertEqual(body["deadline_level"], "ok")
        self.assertIsNone(body["oldest_pending_at"])
        self.assertEqual(body["rejected_sales"], 1)

    def test_young_pending_sale_is_ok(self):
        sale = q._sale("p-1", 1)
        sale.timestamp = self._utc_now() - timedelta(hours=23)
        self._add(sale)
        self.assertEqual(self.client.get("/api/v1/eet/status").json()["deadline_level"], "ok")


class TestResponseParsing(unittest.TestCase):
    def _parse(self, xml):
        return EETSoapClient(environment="playground").parse_response(xml)

    def test_entities_are_not_expanded(self):
        xml = (
            '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY big "EXPANDED"><!ENTITY file SYSTEM "file:///etc/hostname">]>'
            '<Odpoved><Chyba kod="4">a &big; b &file; c</Chyba></Odpoved>'
        )
        res = self._parse(xml)
        self.assertEqual(res["kod"], 4)
        self.assertNotIn("EXPANDED", res["chyba_msg"])
        with open("/etc/hostname") as f:
            self.assertNotIn(f.read().strip(), res["chyba_msg"])

    def test_comments_do_not_break_parsing(self):
        res = self._parse('<Odpoved><!-- note --><Potvrzeni pok="abc"/></Odpoved>')
        self.assertEqual(res["pok"], "abc")

    def test_warnings_are_collected(self):
        res = self._parse('<Odpoved><Potvrzeni pok="abc"/><Varovani kod_varov="3">Datum je stary</Varovani></Odpoved>')
        self.assertEqual(res["warnings"], ["Varování 3: Datum je stary"])


class TestWarningsStored(q.QueueCase):
    WARNED = q.ENVELOPE.format(q.ODPOVED.format(
        '<eet:Potvrzeni pok="11111111-2222-4333-8444-555555555555-ff" test="true"/>'
        '<eet:Varovani kod_varov="3">Datum je stary</eet:Varovani>'
    ))

    def _use_playground_cert(self):
        db = SessionLocal()
        try:
            cfg = db.query(StoreConfigModel).first()
            cfg.eet_cert_path = q.PLAYGROUND_CERT
            cfg.set_encrypted_cert_password(q.PLAYGROUND_PWD)
            db.commit()
        finally:
            db.close()

    def _audit(self):
        db = SessionLocal()
        try:
            return [(a.action, a.status, a.error_message) for a in db.query(EetAuditLogModel).all()]
        finally:
            db.close()

    def test_first_send_keeps_the_warning_on_an_accepted_sale(self):
        from tests.test_eet_resend import _cash_payload
        self._use_playground_cert()
        with patch("services.eet_soap.requests.post", return_value=q._response(self.WARNED)):
            res = self.client.post("/api/v1/sales/", json=_cash_payload("w-1"))
        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(self._rows()["w-1"].eet_status, "EVD_OK")
        self.assertIn(("FIRST_SEND", "EVD_OK", "Varování 3: Datum je stary"), self._audit())

    def test_resend_keeps_the_warning_on_an_accepted_sale(self):
        self._use_playground_cert()
        self._add(q._sale("w-2", 1))
        with patch("services.eet_soap.requests.post", return_value=q._response(self.WARNED)):
            res = self.client.post("/api/v1/eet/process-queue")
        self.assertEqual(res.json()["processed_count"], 1, res.text)
        self.assertIn(("RETRY_SEND", "EVD_OK", "Varování 3: Datum je stary"), self._audit())


if __name__ == "__main__":
    unittest.main()
