"""EET safety (audit C1, C2): no fabricated POK/PKP/BKP, no send without a valid matching certificate."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, pkcs12
from cryptography.x509.oid import NameOID

from services.eet_crypto import EETCryptoManager
from services.eet_service import CzechEETService
from services.eet_soap import EETSoapClient

PLAYGROUND_CERT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "certs", "CA_EET-Playground-CZ00000019.p12")
)
PLAYGROUND_PWD = "aaaa1111"
PWD = "testpass"

POK_RESPONSE = (
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
    '<soapenv:Body><eet:Odpoved xmlns:eet="http://fs.gov.cz/eet/schema/v4">'
    '<eet:Hlavicka uuid_zpravy="x"/>'
    '<eet:Potvrzeni pok="11111111-2222-4333-8444-555555555555-ff" test="true"/>'
    "</eet:Odpoved></soapenv:Body></soapenv:Envelope>"
)
OVERENI_OK_RESPONSE = (
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
    '<soapenv:Body><eet:Odpoved xmlns:eet="http://fs.gov.cz/eet/schema/v4">'
    '<eet:Chyba kod="0" test="true">Datova zprava evidovane trzby v overovacim modu byla zpracovana</eet:Chyba>'
    "</eet:Odpoved></soapenv:Body></soapenv:Envelope>"
)


def _make_p12(cn="CZ00000019", issuer_cn="Test CA", days_before=1, days_after=365):
    """Writes a self-signed .p12 to a temp file and returns its path."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer_cn)]))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=days_before))
        .not_valid_after(now + timedelta(days=days_after))
        .sign(key, hashes.SHA256())
    )
    data = pkcs12.serialize_key_and_certificates(
        name=b"t", key=key, cert=cert, cas=None, encryption_algorithm=BestAvailableEncryption(PWD.encode())
    )
    fd, path = tempfile.mkstemp(suffix=".p12")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return path


def _response(text, status=200):
    res = MagicMock()
    res.status_code = status
    res.text = text
    return res


SALE = {"receiptNumber": "2026-000010", "totalAmount": 250.0, "timestamp": "2026-11-19T10:00:00Z"}


def _cfg(cert_path, password=PWD, environment="playground", dic="CZ00000019", **extra):
    return {
        "dic": dic,
        "id_provozovny": "11",
        "id_pokl": "1",
        "eet_cert_path": cert_path,
        "eet_cert_password": password,
        "eet_environment": environment,
        **extra,
    }


class TestSoapClientNeverFabricatesPok(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = _make_p12()
        mgr = EETCryptoManager(path, PWD)
        os.remove(path)
        cls.key, cls.cert = mgr.private_key, mgr.certificate

    def _send(self, overeni=False, signed=True):
        return EETSoapClient(environment="playground").send_sale_to_eet(
            eic_popl="CZ00000019", id_jednotky="11", id_pokl="1", porad_cis="2026-000001",
            dat_trzby="2026-09-12T10:00:00Z", celk_trzba=100.0, pkp="P", bkp="B", overeni=overeni,
            private_key=self.key if signed else None, certificate=self.cert if signed else None,
        )

    @patch("services.eet_soap.requests.post")
    def test_unsigned_message_is_never_sent(self, mock_post):
        res = self._send(signed=False)
        mock_post.assert_not_called()
        self.assertEqual(res["status"], "ERROR")
        self.assertIsNone(res["fik"])

    @patch("services.eet_soap.requests.post", side_effect=ConnectionError("Network unreachable"))
    def test_unreachable_returns_pending_without_pok(self, _post):
        res = self._send()
        self.assertEqual(res["status"], "OFFLINE_PENDING")
        self.assertIsNone(res["pok"])
        self.assertIsNone(res["fik"])
        self.assertIn("Network unreachable", res["error"])

    @patch("services.eet_soap.requests.post", return_value=_response("oops", status=500))
    def test_http_error_returns_pending_without_pok(self, _post):
        res = self._send()
        self.assertEqual(res["status"], "OFFLINE_PENDING")
        self.assertIsNone(res["pok"])
        self.assertIsNone(res["fik"])

    @patch("services.eet_soap.requests.post", return_value=_response("<a/>"))
    def test_200_without_pok_returns_pending(self, _post):
        res = self._send()
        self.assertEqual(res["status"], "OFFLINE_PENDING")
        self.assertIsNone(res["fik"])

    @patch("services.eet_soap.requests.post", return_value=_response(OVERENI_OK_RESPONSE))
    def test_verification_ok_has_no_pok(self, _post):
        res = self._send(overeni=True)
        self.assertEqual(res["status"], "VERIFIED")
        self.assertIsNone(res["pok"])
        self.assertIsNone(res["fik"])

    @patch("services.eet_soap.requests.post", return_value=_response(POK_RESPONSE))
    def test_real_pok_is_returned(self, _post):
        res = self._send()
        self.assertEqual(res["status"], "EVD_OK")
        self.assertEqual(res["fik"], "11111111-2222-4333-8444-555555555555-ff")


class TestCertificateProblem(unittest.TestCase):
    def setUp(self):
        self.paths = []

    def tearDown(self):
        for p in self.paths:
            os.remove(p)

    def _mgr(self, **kw):
        path = _make_p12(**kw)
        self.paths.append(path)
        return EETCryptoManager(path, PWD)

    def test_valid_matching_cert_has_no_problem(self):
        self.assertIsNone(self._mgr().certificate_problem("CZ00000019", "playground"))

    def test_no_cert(self):
        self.assertIsNotNone(EETCryptoManager().certificate_problem("CZ00000019", "playground"))

    def test_wrong_password(self):
        path = _make_p12()
        self.paths.append(path)
        self.assertIsNotNone(EETCryptoManager(path, "wrong").certificate_problem("CZ00000019", "playground"))

    def test_expired(self):
        problem = self._mgr(days_before=60, days_after=-1).certificate_problem("CZ00000019", "playground")
        self.assertIn("expired", problem)

    def test_not_yet_valid(self):
        problem = self._mgr(days_before=-2).certificate_problem("CZ00000019", "playground")
        self.assertIsNotNone(problem)

    def test_dic_mismatch(self):
        problem = self._mgr(cn="CZ11111111").certificate_problem("CZ22222222", "playground")
        self.assertIn("CZ11111111", problem)

    def test_playground_cert_in_production(self):
        mgr = self._mgr(issuer_cn="playground EETv2 NCA SubCA RSA 05/2026")
        self.assertIsNone(mgr.certificate_problem("CZ00000019", "playground"))
        self.assertIsNotNone(mgr.certificate_problem("CZ00000019", "production"))

    def test_non_rsa_key(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        mgr = self._mgr()
        mgr.private_key = ec.generate_private_key(ec.SECP256R1())
        self.assertIn("RSA", mgr.certificate_problem("CZ00000019", "playground"))

    def test_compute_without_key_raises(self):
        with self.assertRaises(RuntimeError):
            EETCryptoManager().compute_pkp_and_bkp("CZ00000019", "11", "1", "1", "2026-01-01T00:00:00Z", 1.0)


@patch("services.eet_soap.requests.post")
class TestServiceRefusesToSendWithoutValidCert(unittest.TestCase):
    def setUp(self):
        self.paths = []

    def tearDown(self):
        for p in self.paths:
            os.remove(p)

    def _path(self, **kw):
        path = _make_p12(**kw)
        self.paths.append(path)
        return path

    def _assert_refused(self, res, mock_post):
        mock_post.assert_not_called()
        self.assertEqual(res["eet_status"], "OFFLINE_PENDING")
        self.assertFalse(res["is_sent_to_eet"])
        self.assertIsNone(res["fik"])
        self.assertIsNone(res["pok"])
        self.assertIsNone(res["pkp"])
        self.assertIsNone(res["bkp"])
        self.assertTrue(res["error"].startswith("CERT: "))

    def test_no_cert_sends_nothing(self, mock_post):
        self._assert_refused(CzechEETService().sign_and_submit_sale(SALE, _cfg(""), prvni_zaslani=True), mock_post)

    def test_wrong_password_sends_nothing(self, mock_post):
        res = CzechEETService().sign_and_submit_sale(SALE, _cfg(self._path(), password="wrong"), prvni_zaslani=True)
        self._assert_refused(res, mock_post)

    def test_expired_cert_sends_nothing(self, mock_post):
        res = CzechEETService().sign_and_submit_sale(SALE, _cfg(self._path(days_before=60, days_after=-1)), prvni_zaslani=True)
        self._assert_refused(res, mock_post)

    def test_dic_mismatch_sends_nothing(self, mock_post):
        res = CzechEETService().sign_and_submit_sale(SALE, _cfg(self._path(cn="CZ11111111"), dic="CZ22222222"), prvni_zaslani=True)
        self._assert_refused(res, mock_post)

    def test_playground_cert_in_production_sends_nothing(self, mock_post):
        if not os.path.exists(PLAYGROUND_CERT):
            self.skipTest("Playground certificate not present")
        cfg = _cfg(PLAYGROUND_CERT, password=PLAYGROUND_PWD, environment="production")
        self._assert_refused(CzechEETService().sign_and_submit_sale(SALE, cfg, prvni_zaslani=True), mock_post)

    def test_valid_cert_is_sent_and_signed(self, mock_post):
        mock_post.return_value = _response(POK_RESPONSE)
        res = CzechEETService().sign_and_submit_sale(SALE, _cfg(self._path()), prvni_zaslani=True)
        mock_post.assert_called_once()
        self.assertIn(b"wsse:Security", mock_post.call_args.kwargs["data"])
        self.assertEqual(res["eet_status"], "EVD_OK")
        self.assertTrue(res["pkp"])
        self.assertTrue(res["bkp"])

    def test_unreachable_in_online_mode_returns_pending(self, mock_post):
        mock_post.side_effect = ConnectionError("down")
        res = CzechEETService().sign_and_submit_sale(SALE, _cfg(self._path(), eet_mode=0, offline_mode=False), prvni_zaslani=True)
        self.assertEqual(res["eet_status"], "OFFLINE_PENDING")
        self.assertIsNone(res["fik"])
        self.assertFalse(res["is_sent_to_eet"])

    def test_verify_offline_is_error(self, mock_post):
        mock_post.side_effect = ConnectionError("down")
        res = CzechEETService().verify_eet_connection(_cfg(self._path()))
        self.assertEqual(res["status"], "ERROR")
        self.assertIn("down", res["detail"])

    def test_verify_without_cert_is_error_and_sends_nothing(self, mock_post):
        res = CzechEETService().verify_eet_connection(_cfg(""))
        mock_post.assert_not_called()
        self.assertEqual(res["status"], "ERROR")
        self.assertTrue(res["detail"].startswith("CERT: "))

    def test_verify_ok(self, mock_post):
        mock_post.return_value = _response(OVERENI_OK_RESPONSE)
        res = CzechEETService().verify_eet_connection(_cfg(self._path()))
        self.assertEqual(res["status"], "SUCCESS")
        self.assertIsNone(res["fik"])


if __name__ == "__main__":
    unittest.main()
