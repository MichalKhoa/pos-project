import base64
import hashlib
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

from services import eet_ca_client
from services.eet_ca_client import CAEETClient, CAEETError, build_jwt

REQ_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
NAME = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "CZ00000019")])
NOW = datetime.now(timezone.utc)
CERT = (
    x509.CertificateBuilder().subject_name(NAME).issuer_name(NAME).public_key(KEY.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(NOW - timedelta(days=1)).not_valid_after(NOW + timedelta(days=30))
    .sign(KEY, hashes.SHA256())
)
SECRET_PASSWORD = "Zx9Secr3"


class FakeCrypto:
    certificate = CERT
    private_key = KEY


def b64url_decode(part):
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def reply(status, body=None, text=None):
    r = mock.Mock(spec=requests.Response)
    r.status_code = status
    if body is None and text is None:
        r.json.side_effect = ValueError("no body")
    elif text is not None:
        r.json.side_effect = ValueError(text)
    else:
        r.json.return_value = body
    return r


class TestBuildJwt(unittest.TestCase):
    def test_header_payload_and_signature(self):
        token = build_jwt(CERT, KEY, now=1_800_000_000)
        header_b64, payload_b64, sig_b64 = token.split(".")
        header = json.loads(b64url_decode(header_b64))
        payload = json.loads(b64url_decode(payload_b64))
        der = CERT.public_bytes(serialization.Encoding.DER)
        self.assertEqual(header["alg"], "RS256")
        self.assertEqual(header["typ"], "JWT")
        self.assertEqual(header["x5t#S256"], base64.urlsafe_b64encode(hashlib.sha256(der).digest()).rstrip(b"=").decode())
        self.assertNotIn("x5c", header)
        self.assertEqual(payload, {"iat": 1_800_000_000, "exp": 1_800_000_000 + 120})
        self.assertLessEqual(payload["exp"] - payload["iat"], 300)
        # raises InvalidSignature when the token was not signed with the certificate's key
        CERT.public_key().verify(b64url_decode(sig_b64), f"{header_b64}.{payload_b64}".encode(),
                                 padding.PKCS1v15(), hashes.SHA256())
        self.assertNotIn("=", token)


class TestClient(unittest.TestCase):
    def setUp(self):
        self.client = CAEETClient(FakeCrypto(), "production")

    def call(self, response, fn, *args):
        with mock.patch.object(eet_ca_client.requests, "request", return_value=response) as m:
            result = fn(*args)
        return result, m

    def test_only_production_has_a_ca_api(self):
        for env in ("playground", "test", ""):
            with self.assertRaises(CAEETError):
                CAEETClient(FakeCrypto(), env)

    def test_no_certificate_loaded(self):
        empty = mock.Mock(certificate=None, private_key=None)
        with self.assertRaises(CAEETError) as ctx:
            CAEETClient(empty, "production")
        self.assertEqual(ctx.exception.kind, "unauthorized")

    def test_request_renew_sends_bearer_to_production_url(self):
        req_id, m = self.call(reply(201, {"reqId": REQ_ID}), self.client.request_renew)
        self.assertEqual(req_id, REQ_ID)
        args, kwargs = m.call_args
        self.assertEqual(args, ("POST", "https://ca.caeet.gov.cz/api/request/renew"))
        self.assertTrue(kwargs["headers"]["Authorization"].startswith("Bearer "))
        self.assertEqual(kwargs["timeout"], 15)

    def test_status_states(self):
        for body in ({"reqId": REQ_ID, "state": "INPROCESS", "pollAfterSeconds": 2},
                     {"reqId": REQ_ID, "state": "ISSUED"},
                     {"reqId": REQ_ID, "state": "REJECTED", "rejectedReason": "no"}):
            got, m = self.call(reply(200, body), self.client.status, REQ_ID)
            self.assertEqual(got, body)
            self.assertEqual(m.call_args[0], ("GET", f"https://ca.caeet.gov.cz/api/request/{REQ_ID}/status"))

    def test_unknown_state_is_invalid(self):
        with self.assertRaises(CAEETError) as ctx:
            self.call(reply(200, {"reqId": REQ_ID, "state": "WHAT"}), self.client.status, REQ_ID)
        self.assertEqual(ctx.exception.kind, "invalid")

    def test_request_id_must_be_a_uuid(self):
        with mock.patch.object(eet_ca_client.requests, "request") as m:
            with self.assertRaises(CAEETError):
                self.client.status("../../x")
        m.assert_not_called()

    def test_claim_decodes_pkcs12(self):
        body = {"pkcs12": base64.b64encode(b"p12-bytes").decode(), "password": SECRET_PASSWORD,
                "certificate": {"sn": "1", "validFrom": "2026-12-01T00:00:00+00:00",
                                "validTo": "2027-12-01T00:00:00+00:00", "state": "VALID"}}
        got, _ = self.call(reply(200, body), self.client.claim, REQ_ID)
        self.assertEqual(got["pkcs12"], b"p12-bytes")
        self.assertEqual(got["password"], SECRET_PASSWORD)
        self.assertEqual(got["certificate"]["sn"], "1")

    def test_claim_incomplete_answers_are_invalid(self):
        for body in ({}, {"pkcs12": "!!!", "password": "x", "certificate": {}},
                     {"pkcs12": "", "password": "x", "certificate": {}},
                     {"pkcs12": base64.b64encode(b"a").decode(), "certificate": {}}):
            with self.assertRaises(CAEETError) as ctx:
                self.call(reply(200, body), self.client.claim, REQ_ID)
            self.assertEqual(ctx.exception.kind, "invalid")

    def test_ack_204(self):
        got, m = self.call(reply(204), self.client.ack, REQ_ID)
        self.assertIsNone(got)
        self.assertEqual(m.call_args[0], ("POST", f"https://ca.caeet.gov.cz/api/request/{REQ_ID}/ack-download"))

    def test_not_finished(self):
        got, _ = self.call(reply(200, {"count": 1, "data": [REQ_ID]}), self.client.not_finished)
        self.assertEqual(got, [REQ_ID])
        with self.assertRaises(CAEETError):
            self.call(reply(200, {"count": 0}), self.client.not_finished)

    def test_http_errors_map_to_kinds(self):
        cases = {400: "invalid", 401: "unauthorized", 404: "not_found", 409: "conflict",
                 429: "transient", 500: "transient", 503: "transient"}
        for code, kind in cases.items():
            with self.assertRaises(CAEETError) as ctx:
                self.call(reply(code, {"code": 1, "message": "boom"}), self.client.request_renew)
            self.assertEqual(ctx.exception.kind, kind, code)
            self.assertEqual(ctx.exception.http_status, code)

    def test_error_without_json_body(self):
        with self.assertRaises(CAEETError) as ctx:
            self.call(reply(502), self.client.request_renew)
        self.assertEqual(ctx.exception.kind, "transient")

    def test_network_failure_is_transient(self):
        with mock.patch.object(eet_ca_client.requests, "request", side_effect=requests.ConnectTimeout("x")):
            with self.assertRaises(CAEETError) as ctx:
                self.client.request_renew()
        self.assertEqual(ctx.exception.kind, "transient")

    def test_secrets_never_reach_error_text(self):
        token_seen = []

        def capture(method, url, **kwargs):
            token_seen.append(kwargs["headers"]["Authorization"].split(" ", 1)[1])
            return reply(500, {"message": "boom"})

        with mock.patch.object(eet_ca_client.requests, "request", side_effect=capture):
            with self.assertRaises(CAEETError) as ctx:
                self.client.claim(REQ_ID)
        self.assertNotIn(token_seen[0], str(ctx.exception))

    def test_error_body_that_is_not_an_object(self):
        with self.assertRaises(CAEETError) as ctx:
            self.call(reply(502, ["bad gateway"]), self.client.request_renew)
        self.assertEqual(ctx.exception.kind, "transient")

    def test_unexpected_4xx_is_not_transient(self):
        for code in (403, 405, 422, 302):
            with self.assertRaises(CAEETError) as ctx:
                self.call(reply(code, {"message": "x"}), self.client.request_renew)
            self.assertEqual(ctx.exception.kind, "invalid", code)

    def test_redirects_are_not_followed(self):
        _, m = self.call(reply(201, {"reqId": REQ_ID}), self.client.request_renew)
        self.assertIs(m.call_args[1]["allow_redirects"], False)

    def test_non_rsa_key_is_refused_up_front(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        crypto = mock.Mock(certificate=CERT, private_key=ec.generate_private_key(ec.SECP256R1()))
        with self.assertRaises(CAEETError) as ctx:
            CAEETClient(crypto, "production")
        self.assertEqual(ctx.exception.kind, "unauthorized")

if __name__ == "__main__":
    unittest.main()
