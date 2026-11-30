"""EET certificate and environment (audit H5, H6): renewals take effect, failed uploads keep the active
certificate, only playground and production are accepted, and production refuses test responses."""
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from sqlalchemy import create_engine, text

import services.eet_resend_daemon as eet_daemon
from database import SessionLocal
from migrations import normalize_eet_environment
from models import EetAuditLogModel, SaleModel, StoreConfigModel
from services.eet_crypto import EETCryptoManager
from services.eet_service import CzechEETService
from services.eet_soap import EETSoapClient
from tests.temp_db import TempDbTestCase

PLAYGROUND_CERT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "certs", "CA_EET-Playground-CZ00000019.p12")
)
PLAYGROUND_PWD = "aaaa1111"
PWD = "renew-pwd"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)

ENVELOPE = (
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"><soapenv:Body>'
    '<eet:Odpoved xmlns:eet="http://fs.gov.cz/eet/schema/v4"><eet:Hlavicka uuid_zpravy="x"/>{}</eet:Odpoved>'
    "</soapenv:Body></soapenv:Envelope>"
)
LIVE_POK = "11111111-2222-4333-8444-555555555555-01"
TEST_POK = "11111111-2222-4333-8444-555555555555-ff"


def _p12(days):
    """A PKCS#12 for CZ00000019 that expires in `days` days, protected by PWD."""
    now = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "CZ00000019")])
    cert = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(KEY.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=days))
        .sign(KEY, hashes.SHA256())
    )
    blob = pkcs12.serialize_key_and_certificates(
        b"eet", KEY, cert, None, serialization.BestAvailableEncryption(PWD.encode())
    )
    return blob, cert.not_valid_after_utc.isoformat()


class TestCertificateCache(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="pos_cert_")
        self.path = os.path.join(self.dir, "store.p12")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_file_rewritten_in_place_is_reloaded(self):
        svc = CzechEETService()
        old, old_expiry = _p12(30)
        new, new_expiry = _p12(400)
        with open(self.path, "wb") as f:
            f.write(old)
        self.assertEqual(svc.get_crypto_manager(self.path, PWD).get_certificate_info()["not_valid_after"], old_expiry)

        with open(self.path, "wb") as f:
            f.write(new)
        later = os.stat(self.path).st_mtime_ns + 1_000_000_000
        os.utime(self.path, ns=(later, later))
        self.assertEqual(svc.get_crypto_manager(self.path, PWD).get_certificate_info()["not_valid_after"], new_expiry)
        self.assertEqual(len(svc.crypto_managers), 1)

    def test_failed_load_is_not_cached(self):
        svc = CzechEETService()
        with open(self.path, "wb") as f:
            f.write(b"not-a-p12")
        self.assertIsNone(svc.get_crypto_manager(self.path, PWD).certificate)
        self.assertIsNone(svc.get_crypto_manager(os.path.join(self.dir, "missing.p12"), PWD).certificate)
        self.assertEqual(svc.crypto_managers, {})


class UploadCase(TempDbTestCase):
    def setUp(self):
        self.cert_dir = os.path.join(self._tmp, "certs")
        shutil.rmtree(self.cert_dir, ignore_errors=True)
        os.makedirs(self.cert_dir)
        self.path = os.path.join(self.cert_dir, "store.p12")
        db = SessionLocal()
        try:
            db.query(EetAuditLogModel).delete()
            db.query(SaleModel).delete()
            db.query(StoreConfigModel).delete()
            db.add(StoreConfigModel(id=1, dic="CZ00000019", id_provozovny="11", id_pokl="1",
                                    eet_enabled=True, eet_environment="playground"))
            db.commit()
        finally:
            db.close()

    def _upload(self, blob, password=PWD, environment="playground", name="store.p12"):
        with patch("routers.eet.CERTS_DIR", self.cert_dir):
            return self.client.post(
                "/api/v1/eet/upload-cert",
                files={"file": (name, blob, "application/x-pkcs12")},
                data={"password": password, "environment": environment},
            )

    def _config(self):
        db = SessionLocal()
        try:
            cfg = db.query(StoreConfigModel).first()
            return cfg.eet_cert_path, cfg.eet_environment
        finally:
            db.close()


class TestCertificateUpload(UploadCase):
    def test_renewal_with_same_name_and_password_shows_new_expiry(self):
        old, old_expiry = _p12(30)
        new, new_expiry = _p12(400)

        self.assertEqual(self._upload(old).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/eet/status").json()["certificate"]["not_valid_after"], old_expiry)
        # The resend daemon keeps its own service, and so its own cache
        self.assertEqual(eet_daemon.eet_service.get_crypto_manager(self.path, PWD)
                         .get_certificate_info()["not_valid_after"], old_expiry)

        self.assertEqual(self._upload(new).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/eet/status").json()["certificate"]["not_valid_after"], new_expiry)
        self.assertEqual(eet_daemon.eet_service.get_crypto_manager(self.path, PWD)
                         .get_certificate_info()["not_valid_after"], new_expiry)

    def test_failed_upload_keeps_the_active_file(self):
        good, _ = _p12(30)
        self.assertEqual(self._upload(good).status_code, 200)

        for blob, password in ((b"not-a-p12", PWD), (good, "wrong")):
            with self.subTest(password=password):
                self.assertEqual(self._upload(blob, password).status_code, 400)
                with open(self.path, "rb") as f:
                    self.assertEqual(f.read(), good)
                self.assertEqual(os.listdir(self.cert_dir), ["store.p12"])
                self.assertEqual(self._config(), (self.path, "playground"))
        self.assertTrue(self.client.get("/api/v1/eet/status").json()["certificate"]["loaded"])

    def test_settings_window_upload_validates_before_replacing(self):
        import settings_gui
        good, _ = _p12(30)
        src = os.path.join(self._tmp, "store.p12")
        api = settings_gui.SettingsAPI()
        with patch("settings_gui.CERTS_DIR", self.cert_dir):
            with open(src, "wb") as f:
                f.write(good)
            self.assertTrue(api.upload_eet_cert(src, PWD)["success"])

            with open(src, "wb") as f:
                f.write(b"not-a-p12")
            self.assertFalse(api.upload_eet_cert(src, PWD)["success"])
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), good)
        self.assertEqual(os.listdir(self.cert_dir), ["store.p12"])
        self.assertEqual(self._config()[0], self.path)


class TestEnvironmentValues(UploadCase):
    def test_soap_client_refuses_unknown_environment(self):
        for env in ("prod", "", "Production"):
            with self.subTest(env=env), self.assertRaises(ValueError):
                EETSoapClient(environment=env)

    def test_upload_refuses_unknown_environment(self):
        good, _ = _p12(30)
        res = self._upload(good, environment="prod")
        self.assertEqual(res.status_code, 422, res.text)
        self.assertEqual(os.listdir(self.cert_dir), [])
        self.assertEqual(self._config(), ("", "playground"))

    def test_config_save_refuses_unknown_environment(self):
        res = self.client.post("/api/v1/config", json={"eetEnvironment": "prod", "storeName": "X"})
        self.assertEqual(res.status_code, 422, res.text)
        self.assertEqual(self._config()[1], "playground")
        res = self.client.post("/api/v1/config", json={"eetEnvironment": "production"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self._config()[1], "production")

    def test_settings_window_save_refuses_unknown_environment(self):
        import settings_gui
        res = settings_gui.SettingsAPI().save_settings({"config": {"eetEnvironment": "prod", "storeName": "X"}})
        self.assertFalse(res["success"])
        self.assertEqual(self._config()[1], "playground")

    @patch("services.eet_soap.requests.post")
    def test_stored_unknown_environment_is_a_refusal_not_a_send(self, mock_post):
        db = SessionLocal()
        try:
            db.query(StoreConfigModel).first().eet_environment = "prod"
            db.add(SaleModel(
                id="env-1", receipt_number="2026-000501", timestamp=datetime(2026, 11, 29, 10, 0),
                total_amount=121.0, cash_rounding=0.0, payment_method="card", tax_summary={},
                eet_status="OFFLINE_PENDING", is_sent_to_eet=False, eet_retry_count=1,
            ))
            db.commit()
        finally:
            db.close()

        self.assertEqual(eet_daemon.resend_pending_offline_sales(), 0)
        mock_post.assert_not_called()
        db = SessionLocal()
        try:
            sale = db.query(SaleModel).get("env-1")
            self.assertEqual((sale.eet_status, sale.eet_retry_count), ("OFFLINE_PENDING", 1))
            log = db.query(EetAuditLogModel).filter_by(sale_id="env-1").one()
            self.assertTrue(log.error_message.startswith("CONFIG:"), log.error_message)
        finally:
            db.close()


class TestNormalizeEnvironmentMigration(unittest.TestCase):
    def test_unknown_values_become_playground(self):
        engine = create_engine("sqlite:///:memory:")
        with engine.connect() as conn:
            conn.execute(text("CREATE TABLE store_config (id INTEGER PRIMARY KEY, eet_environment VARCHAR)"))
            conn.execute(text("INSERT INTO store_config VALUES (1, 'prod'), (2, 'production'), "
                              "(3, 'playground'), (4, NULL)"))
            conn.commit()

        self.assertEqual(normalize_eet_environment(engine), 2)
        self.assertEqual(normalize_eet_environment(engine), 0)
        with engine.connect() as conn:
            rows = dict(conn.execute(text("SELECT id, eet_environment FROM store_config")).fetchall())
        self.assertEqual(rows, {1: "playground", 2: "production", 3: "playground", 4: "playground"})

    def test_no_store_config_table(self):
        self.assertEqual(normalize_eet_environment(create_engine("sqlite:///:memory:")), 0)


class TestProductionRefusesTestResponses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mgr = EETCryptoManager(PLAYGROUND_CERT, PLAYGROUND_PWD)
        cls.key, cls.cert = mgr.private_key, mgr.certificate

    def _send(self, environment, potvrzeni):
        res = MagicMock(status_code=200, text=ENVELOPE.format(potvrzeni))
        with patch("services.eet_soap.requests.post", return_value=res):
            return EETSoapClient(environment=environment).send_sale_to_eet(
                eic_popl="CZ00000019", id_jednotky="11", id_pokl="1", porad_cis="2026-000001",
                dat_trzby="2026-09-12T10:00:00Z", celk_trzba=100.0, pkp="P", bkp="B",
                private_key=self.key, certificate=self.cert,
            )

    def test_production_refuses_test_flag_and_ff_pok(self):
        for potvrzeni in (f'<eet:Potvrzeni pok="{LIVE_POK}" test="true"/>', f'<eet:Potvrzeni pok="{LIVE_POK}" test="1"/>',
                          f'<eet:Potvrzeni pok="{TEST_POK}"/>'):
            with self.subTest(potvrzeni=potvrzeni):
                res = self._send("production", potvrzeni)
                self.assertEqual(res["status"], "ERROR")
                self.assertIsNone(res.get("fik"))
                self.assertIsNone(res.get("pok"))

    def test_live_production_response_and_playground_test_response_pass(self):
        self.assertEqual(self._send("production", f'<eet:Potvrzeni pok="{LIVE_POK}"/>')["fik"], LIVE_POK)
        res = self._send("playground", f'<eet:Potvrzeni pok="{TEST_POK}" test="true"/>')
        self.assertEqual((res["status"], res["fik"]), ("EVD_OK", TEST_POK))


if __name__ == "__main__":
    unittest.main()
