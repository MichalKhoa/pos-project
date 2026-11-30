"""Seller identity (audit M1, M7): one validator, no made-up defaults, invalid EET data never sent."""
import os
import sys
import unittest
from datetime import datetime
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine, text

import services.eet_resend_daemon as eet_daemon
from database import SessionLocal
from migrations import clear_placeholder_identity
from models import EetAuditLogModel, SaleModel, StoreConfigModel
from services.eet_service import CzechEETService
from services.store_identity import (
    dic_ico_problem, dic_problem, ico_problem, id_pokl_problem, id_provozovny_problem, porad_cis_problem,
)
from tests.escpos_helpers import print_sale, receipt_lines
from tests.temp_db import TempDbTestCase
from tests.test_eet_queue import PLAYGROUND_CERT, PLAYGROUND_PWD, POK, _response

STORE = {
    "eic_popl": "CZ00000019", "id_provozovny": "11", "id_pokl": "1",
    "eet_cert_path": PLAYGROUND_CERT, "eet_cert_password": PLAYGROUND_PWD, "eet_environment": "playground",
}


class TestRules(unittest.TestCase):
    def test_ico_check_digit(self):
        self.assertIsNone(ico_problem("27082440"))
        self.assertIsNone(ico_problem("25596641"))
        for bad in ("12345678", "2708244", "270824400", "2708244a", "", None,
                    "\uff12\uff17\uff10\uff18\uff12\uff14\uff14\uff10"):
            with self.subTest(bad=bad):
                self.assertIsNotNone(ico_problem(bad))

    def test_dic_format(self):
        for good in ("CZ27082440", "CZ123456789", "CZ1234567890"):
            self.assertIsNone(dic_problem(good), good)
        for bad in ("27082440", "cz27082440", "CZ1234567", "CZ12345678901", "", None):
            self.assertIsNotNone(dic_problem(bad), bad)

    def test_company_dic_must_match_ico(self):
        self.assertIsNotNone(dic_ico_problem("27082440", "CZ87654321"))
        self.assertIsNone(dic_ico_problem("27082440", "CZ27082440"))
        # A 9 or 10 digit DIČ is a birth number: not compared with the IČO
        self.assertIsNone(dic_ico_problem("27082440", "CZ8001011234"))
        self.assertIsNone(dic_ico_problem("27082440", ""))

    def test_id_provozovny(self):
        for good in ("1", "11", "999999999"):
            self.assertIsNone(id_provozovny_problem(good), good)
        for bad in ("0", "011", "1000000000", "1a", "", None, "\uff11\uff11"):
            self.assertIsNotNone(id_provozovny_problem(bad), bad)

    def test_id_pokl_and_porad_cis(self):
        self.assertIsNone(id_pokl_problem("KASA-7 /a,b.c:d;#_"))
        self.assertIsNone(id_pokl_problem("x" * 20))
        for bad in ("x" * 21, "a!b", "Č1", ""):
            self.assertIsNotNone(id_pokl_problem(bad), bad)
        self.assertIsNone(porad_cis_problem("2026-0000042"))
        self.assertIsNone(porad_cis_problem("x" * 25))
        for bad in ("x" * 26, "2026!1", "", None):
            self.assertIsNotNone(porad_cis_problem(bad), bad)


class TestPreflight(unittest.TestCase):
    """A message the schema refuses is terminal ERROR with VALIDATION:, and nothing is posted."""

    def _submit(self, store=None, **sale):
        sale_data = {"receiptNumber": "2026-000001", "totalAmount": 100.0,
                     "timestamp": datetime(2026, 11, 30, 10, 0), **sale}
        return CzechEETService().sign_and_submit_sale(sale_data, {**STORE, **(store or {})}, prvni_zaslani=True)

    @patch("services.eet_soap.requests.post")
    def test_invalid_fields_are_not_sent(self, mock_post):
        cases = (
            ({"id_provozovny": ""}, {}, "provozovny"),
            ({"id_pokl": "x" * 21}, {}, "pokladny"),
            ({}, {"receiptNumber": "2026!0001"}, "účtenky"),
            ({}, {"totalAmount": 100_000_000.0}, "100 000 000"),
        )
        for store, sale, needle in cases:
            with self.subTest(needle=needle):
                res = self._submit(store, **sale)
                self.assertEqual(res["eet_status"], "ERROR")
                self.assertTrue(res["error"].startswith("VALIDATION:"), res["error"])
                self.assertIn(needle, res["error"])
                self.assertIsNone(res["fik"])
        mock_post.assert_not_called()

    @patch("services.eet_soap.requests.post", return_value=_response(POK))
    def test_negative_zero_is_sent_as_zero(self, mock_post):
        self._submit(totalAmount=-0.0)
        xml = mock_post.call_args.kwargs["data"].decode("utf-8")
        self.assertIn('celk_trzba="0.00"', xml)


class IdentityCase(TempDbTestCase):
    def _store(self, **fields):
        db = SessionLocal()
        try:
            db.query(EetAuditLogModel).delete()
            db.query(SaleModel).delete()
            db.query(StoreConfigModel).delete()
            db.add(StoreConfigModel(id=1, **fields))
            db.commit()
        finally:
            db.close()

    def _config(self):
        db = SessionLocal()
        try:
            return db.query(StoreConfigModel).first()
        finally:
            db.close()


class TestSettingsSave(IdentityCase):
    def setUp(self):
        self._store(ico="27082440", dic="CZ27082440", eet_enabled=False, id_provozovny="", id_pokl="")

    def test_invalid_identity_is_refused_with_the_field(self):
        cases = (
            ({"ico": ""}, "ico"),
            ({"ico": "12345678"}, "ico"),
            ({"dic": "CZ87654321"}, "dic"),
            ({"dic": "CZ123"}, "dic"),
            ({"eetEnabled": True}, "idProvozovny"),
            ({"eetEnabled": True, "idProvozovny": "11", "idPokl": "x" * 21}, "idPokl"),
        )
        for body, field in cases:
            with self.subTest(body=body):
                res = self.client.post("/api/v1/config", json=body)
                self.assertEqual(res.status_code, 422, res.text)
                self.assertEqual(res.json()["detail"]["field"], field)
        cfg = self._config()
        self.assertEqual((cfg.ico, cfg.dic, cfg.eet_enabled), ("27082440", "CZ27082440", False))

    def test_empty_dic_is_allowed_with_eet_off(self):
        res = self.client.post("/api/v1/config", json={"dic": ""})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self._config().dic, "")

    def test_eet_on_needs_a_dic(self):
        self.client.post("/api/v1/config", json={"dic": ""})
        res = self.client.post("/api/v1/config", json={"eetEnabled": True, "idProvozovny": "11", "idPokl": "1"})
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"]["field"], "dic")

    def test_complete_identity_enables_eet_and_values_are_trimmed(self):
        res = self.client.post("/api/v1/config", json={
            "eetEnabled": True, "idProvozovny": " 22 ", "idPokl": "KASA-7", "ico": "27082440 "})
        self.assertEqual(res.status_code, 200, res.text)
        cfg = self._config()
        self.assertEqual((cfg.eet_enabled, cfg.id_provozovny, cfg.id_pokl, cfg.ico), (True, "22", "KASA-7", "27082440"))

    def test_other_settings_save_with_an_old_invalid_identity(self):
        self._store(ico="", dic="", eet_enabled=False)
        res = self.client.post("/api/v1/config", json={"storeName": "Novák", "ico": ""})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self._config().store_name, "Novák")

    def test_ico_and_dic_corrected_one_field_at_a_time(self):
        self._store(ico="27082440", dic="CZ27082440", eet_enabled=True, id_provozovny="11", id_pokl="1")
        self.assertEqual(self.client.post("/api/v1/config", json={"ico": "25596641"}).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/config", json={"dic": "CZ25596641"}).status_code, 200)
        cfg = self._config()
        self.assertEqual((cfg.ico, cfg.dic), ("25596641", "CZ25596641"))

    def test_settings_window_uses_the_same_rules(self):
        import settings_gui
        api = settings_gui.SettingsAPI()
        with patch("settings_gui.write_env_file") as write_env:
            res = api.save_settings({"env": {"X": "1"}, "config": {"ico": "12345678", "storeName": "X"}})
        self.assertFalse(res["success"])
        write_env.assert_not_called()
        self.assertEqual(res["field"], "ico")
        self.assertNotEqual(self._config().store_name, "X")
        # The window sends every field; unchanged identity fields do not block a save
        res = api.save_settings({"config": {"ico": "27082440", "dic": "CZ27082440", "eetEnabled": False,
                                            "idProvozovny": "", "idPokl": "", "storeName": "Y"}})
        self.assertTrue(res["success"], res)
        self.assertEqual(self._config().store_name, "Y")


class TestNoMadeUpValues(IdentityCase):
    def test_new_store_config_has_empty_identity(self):
        db = SessionLocal()
        try:
            db.query(StoreConfigModel).delete()
            db.commit()
        finally:
            db.close()
        body = self.client.get("/api/v1/config").json()
        self.assertEqual((body["ico"], body["dic"], body["idProvozovny"], body["idPokl"]), ("", "", "", ""))
        self.assertNotIn("registerNo", body)

    def test_status_and_verify_without_dic(self):
        self._store(dic="", id_provozovny="", id_pokl="")
        status = self.client.get("/api/v1/eet/status").json()
        self.assertEqual((status["dic"], status["id_provozovny"], status["id_pokl"]), ("", "", ""))
        res = self.client.post("/api/v1/eet/verify")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["status"], "ERROR")
        self.assertIn("DIČ", res.json()["detail"])


class TestQueueValidation(IdentityCase):
    @patch("services.eet_soap.requests.post")
    def test_daemon_marks_invalid_sale_terminal_without_counting(self, mock_post):
        self._store(dic="CZ00000019", id_provozovny="11", id_pokl="1", eet_enabled=True,
                    eet_cert_path=PLAYGROUND_CERT)
        db = SessionLocal()
        try:
            db.query(StoreConfigModel).first().set_encrypted_cert_password(PLAYGROUND_PWD)
            db.add(SaleModel(
                id="v-1", receipt_number="2026-000601", timestamp=datetime(2026, 11, 30, 10, 0),
                total_amount=121.0, cash_rounding=0.0, payment_method="card", tax_summary={},
                eet_status="OFFLINE_PENDING", is_sent_to_eet=False, eet_retry_count=1,
                eic_popl="CZ00000019", id_provozovny="011", id_pokl="1",
            ))
            db.commit()
        finally:
            db.close()

        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 0)
        mock_post.assert_not_called()
        db = SessionLocal()
        try:
            sale = db.get(SaleModel, "v-1")
            self.assertEqual((sale.eet_status, sale.eet_retry_count), ("ERROR", 1))
            log = db.query(EetAuditLogModel).filter_by(sale_id="v-1").one()
            self.assertTrue(log.error_message.startswith("VALIDATION:"), log.error_message)
        finally:
            db.close()

    def test_invalid_client_receipt_number_is_replaced(self):
        from tests.test_eet_resend import _cash_payload
        self._store(eet_enabled=False)
        payload = {**_cash_payload("rn-1"), "receiptNumber": "2026!000001"}
        res = self.client.post("/api/v1/sales/", json=payload)
        self.assertEqual(res.status_code, 201, res.text)
        db = SessionLocal()
        try:
            number = db.get(SaleModel, "rn-1").receipt_number
        finally:
            db.close()
        self.assertNotEqual(number, "2026!000001")
        self.assertIsNone(porad_cis_problem(number))


class TestPlaceholderMigration(unittest.TestCase):
    def test_clears_only_the_old_placeholders(self):
        engine = create_engine("sqlite:///:memory:")
        with engine.connect() as conn:
            conn.execute(text("CREATE TABLE store_config (id INTEGER PRIMARY KEY, ico VARCHAR, dic VARCHAR, "
                              "id_provozovny VARCHAR, id_pokl VARCHAR)"))
            conn.execute(text("INSERT INTO store_config VALUES (1, '12345678', 'CZ12345678', '11', '1'), "
                              "(2, '27082440', 'CZ27082440', '11', '1')"))
            conn.commit()
        self.assertEqual(clear_placeholder_identity(engine), 2)
        self.assertEqual(clear_placeholder_identity(engine), 0)
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT * FROM store_config ORDER BY id")).fetchall()
        self.assertEqual([tuple(r) for r in rows],
                         [(1, "", "", "11", "1"), (2, "27082440", "CZ27082440", "11", "1")])

    def test_no_store_config_table(self):
        self.assertEqual(clear_placeholder_identity(create_engine("sqlite:///:memory:")), 0)


class TestReceiptHeader(unittest.TestCase):
    SALE = {"receiptNumber": "2026-000123", "timestamp": "2026-11-16T14:05:09", "paymentMethod": "card",
            "totalAmount": 10.0, "taxSummary": {}, "items": [{"name": "A", "price": 10, "quantity": 1, "vat": 21}]}

    def _header(self, **store):
        _, printer = print_sale(self.SALE, {"storeName": "S", "printerPaperWidth": "80", **store})
        return "\n".join(receipt_lines(printer)[:8])

    def test_empty_dic_and_ids_print_nothing(self):
        text_ = self._header(ico="27082440", dic="")
        self.assertIn("IČO: 27082440 (Plátce DPH)", text_)
        self.assertNotIn("DIČ", text_)
        self.assertNotIn("Provozovna", text_)
        self.assertNotIn("Pokladna", text_)

    def test_register_is_named_by_id_pokl(self):
        text_ = self._header(ico="27082440", dic="CZ27082440", idProvozovny="11", idPokl="KASA-7",
                             registerNo="Pokladna #01")
        self.assertIn("Provozovna: 11 | Pokladna: KASA-7", text_)
        self.assertNotIn("#01", text_)


if __name__ == "__main__":
    unittest.main()
