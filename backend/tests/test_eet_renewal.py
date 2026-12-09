"""EET certificate auto-renewal (docs/plans/EET_CERT_RENEWAL_PLAN.md, phase 2). The CA is a fake client."""
import os
import shutil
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

import services.eet_renewal as renewal
import services.eet_resend_daemon as eet_daemon
from database import SessionLocal
from models import StoreConfigModel
from services.eet_ca_client import CAEETError, INVALID, TRANSIENT, UNAUTHORIZED
from services.eet_crypto import EETCryptoManager
from tests.temp_db import TempDbTestCase

REQ_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
OLD_PWD = "oldpass1"
NEW_PWD = "Nw9pass2"
DIC = "CZ00000019"
NOW = datetime.now(timezone.utc)


def make_p12(password, days_after, cn=DIC, issuer_cn="EET CA 2"):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer_cn)]))
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(NOW - timedelta(days=max(1, 1 - days_after)))
        .not_valid_after(NOW + timedelta(days=days_after))
        .sign(key, hashes.SHA256())
    )
    data = pkcs12.serialize_key_and_certificates(
        name=b"t", key=key, cert=cert, cas=None, encryption_algorithm=BestAvailableEncryption(password.encode()))
    return data, cert


class FakeCA:
    """Stands in for CAEETClient. `script` holds what the CA answers; `calls` records what was asked."""
    open_ids = []
    states = [{"state": "ISSUED"}]
    claim_result = None
    renew_error = None
    ack_error = None
    calls = []
    on_ack = None
    on_first_call = None

    def __init__(self, crypto, environment):
        type(self).calls.append(("init", environment))

    def _record(self, name):
        if type(self).on_first_call and not type(self).calls_after_init():
            type(self).on_first_call()
        type(self).calls.append((name,))

    @classmethod
    def calls_after_init(cls):
        return len(cls.calls) > 1

    def not_finished(self):
        self._record("not_finished")
        if self.renew_error and self.renew_error[0] == "not_finished":
            raise self.renew_error[1]
        return list(self.open_ids)

    def request_renew(self):
        self._record("request_renew")
        return REQ_ID

    def status(self, req_id):
        self._record("status")
        state = type(self).states.pop(0) if len(type(self).states) > 1 else type(self).states[0]
        return state

    def claim(self, req_id):
        self._record("claim")
        return type(self).claim_result

    def ack(self, req_id):
        self._record("ack")
        if type(self).on_ack:
            type(self).on_ack()
        if type(self).ack_error:
            raise type(self).ack_error

    @classmethod
    def names(cls):
        return [c[0] for c in cls.calls]


def reset_fake(**fields):
    FakeCA.open_ids = []
    FakeCA.states = [{"state": "ISSUED"}]
    FakeCA.claim_result = None
    FakeCA.renew_error = None
    FakeCA.ack_error = None
    FakeCA.calls = []
    FakeCA.on_ack = None
    FakeCA.on_first_call = None
    for key, value in fields.items():
        setattr(FakeCA, key, value)


class RenewalCase(TempDbTestCase):
    def setUp(self):
        self.certs = tempfile.mkdtemp(prefix="pos_certs_")
        self.addCleanup(shutil.rmtree, self.certs, True)
        patches = [
            patch.object(renewal, "CERTS_DIR", self.certs),
            patch.object(renewal, "CAEETClient", FakeCA),
            patch.object(renewal, "_sleep", MagicMock()),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        renewal.eet_service.crypto_managers.clear()
        reset_fake()
        self.db = SessionLocal()
        self.addCleanup(self.db.close)
        self.db.query(StoreConfigModel).delete()
        self.db.commit()
        self.old_cert = None

    def seed(self, days_left=20, environment="production", enabled=True, auto_renew=True, **fields):
        data, self.old_cert = make_p12(OLD_PWD, days_left)
        self.old_path = os.path.join(self.certs, "old.p12")
        with open(self.old_path, "wb") as f:
            f.write(data)
        config = StoreConfigModel(id=1, dic=DIC, eet_enabled=enabled, eet_environment=environment,
                                  eet_cert_path=self.old_path, eet_auto_renew=auto_renew, **fields)
        config.set_encrypted_cert_password(OLD_PWD)
        self.db.add(config)
        self.db.commit()
        return config

    def issue(self, days_after=366, **kwargs):
        data, cert = make_p12(NEW_PWD, days_after, **kwargs)
        FakeCA.claim_result = {"pkcs12": data, "password": NEW_PWD, "certificate": {"sn": "x"}}
        return cert

    def config(self):
        self.db.expire_all()
        return self.db.query(StoreConfigModel).first()

    def assertUntouched(self):
        config = self.config()
        self.assertEqual(config.eet_cert_path, self.old_path)
        self.assertEqual(config.get_decrypted_cert_password(), OLD_PWD)
        self.assertEqual(os.listdir(self.certs), ["old.p12"])


class TestRenewalFlow(RenewalCase):
    def test_due_certificate_is_renewed_and_used(self):
        self.seed(days_left=20)
        new_cert = self.issue()
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual((result["status"], result["acknowledged"]), ("renewed", True))
        self.assertEqual(FakeCA.names(), ["init", "not_finished", "request_renew", "status", "claim", "ack"])
        config = self.config()
        expected = os.path.join(self.certs, f"eet_{new_cert.serial_number:x}.p12")
        self.assertEqual(config.eet_cert_path, expected)
        self.assertEqual(config.get_decrypted_cert_password(), NEW_PWD)
        self.assertTrue(os.path.exists(self.old_path))  # the old file stays
        self.assertEqual(sorted(os.listdir(self.certs)), sorted(["old.p12", os.path.basename(expected)]))
        self.assertEqual(os.stat(expected).st_mode & 0o777, 0o600)
        self.assertIsNone(config.eet_renew_req_id)
        self.assertIsNone(config.eet_renew_last_error)
        self.assertEqual(config.eet_renewed_at, NOW.isoformat())
        signer = renewal.eet_service.get_crypto_manager(config.eet_cert_path, config.get_decrypted_cert_password())
        self.assertEqual(signer.certificate.serial_number, new_cert.serial_number)

    def test_sixty_days_left_requests_nothing(self):
        self.seed(days_left=60)
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual(result["reason"], "not_due")
        self.assertEqual(FakeCA.calls, [])

    def test_inprocess_then_issued_waits_the_poll_interval(self):
        self.seed()
        self.issue()
        FakeCA.states = [{"state": "INPROCESS", "pollAfterSeconds": 7}, {"state": "ISSUED"}]
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual(result["status"], "renewed")
        renewal._sleep.assert_called_once_with(7)

    def test_still_inprocess_after_the_wait_budget_is_left_pending(self):
        self.seed()
        FakeCA.states = [{"state": "INPROCESS", "pollAfterSeconds": 30}]
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual(result["status"], "pending")
        self.assertEqual(renewal._sleep.call_count, 2)  # 2 x 30 s fits the 60 s budget, a third does not
        config = self.config()
        self.assertEqual(config.eet_renew_req_id, REQ_ID)
        self.assertEqual(config.eet_renew_retry_after, (NOW + timedelta(seconds=300)).isoformat())
        self.assertUntouched()
        # back-off: the next cycle a minute later does not call the CA
        reset_fake()
        self.assertEqual(renewal.renew_certificate_if_due(self.db, NOW + timedelta(seconds=60))["reason"], "backoff")
        self.assertEqual(FakeCA.calls, [])

    def test_open_request_is_resumed_and_no_second_one_is_created(self):
        self.seed(eet_renew_req_id=REQ_ID)
        self.issue()
        FakeCA.open_ids = [REQ_ID]
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual(result["status"], "renewed")
        self.assertNotIn("request_renew", FakeCA.names())

    def test_open_request_found_at_the_ca_without_local_state(self):
        self.seed()
        self.issue()
        FakeCA.open_ids = [REQ_ID]
        renewal.renew_certificate_if_due(self.db, NOW)
        self.assertNotIn("request_renew", FakeCA.names())

    def test_resume_works_even_when_the_certificate_is_not_due(self):
        self.seed(days_left=200, eet_renew_req_id=REQ_ID)
        self.issue()
        FakeCA.open_ids = [REQ_ID]
        self.assertEqual(renewal.renew_certificate_if_due(self.db, NOW)["status"], "renewed")

    def test_stale_request_id_is_cleared_when_not_due(self):
        self.seed(days_left=200, eet_renew_req_id=REQ_ID)
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual(result["reason"], "not_due")
        self.assertIsNone(self.config().eet_renew_req_id)
        self.assertNotIn("request_renew", FakeCA.names())

    def test_ack_is_sent_only_after_the_config_is_committed(self):
        self.seed()
        new_cert = self.issue()
        seen = {}

        def at_ack():
            other = SessionLocal()  # another session sees committed data only
            try:
                seen["path"] = other.query(StoreConfigModel).first().eet_cert_path
            finally:
                other.close()

        FakeCA.on_ack = at_ack
        renewal.renew_certificate_if_due(self.db, NOW)
        self.assertTrue(seen["path"].endswith(f"eet_{new_cert.serial_number:x}.p12"))

    def test_renewal_does_not_hold_the_send_lock(self):
        self.seed()
        self.issue()
        held = []
        FakeCA.on_first_call = lambda: held.append(eet_daemon._send_lock.locked())
        with patch.object(eet_daemon, "renew_certificate_if_due", renewal.renew_certificate_if_due):
            eet_daemon.renew_certificate_cycle()
        self.assertEqual(held, [False])
        self.assertIn("claim", FakeCA.names())


class TestRefusedDownloads(RenewalCase):
    def refuse(self, expected_text):
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual(result["status"], "error")
        self.assertIn(expected_text, result["message"])
        self.assertNotIn("ack", FakeCA.names())
        self.assertUntouched()
        config = self.config()
        self.assertIn(expected_text, config.eet_renew_last_error)
        self.assertEqual(config.eet_renew_retry_after, (NOW + timedelta(days=1)).isoformat())

    def test_file_that_does_not_load(self):
        self.seed()
        data, _ = make_p12(NEW_PWD, 366)
        FakeCA.claim_result = {"pkcs12": data, "password": "wrong-pass", "certificate": {}}
        self.refuse("does not load")

    def test_wrong_dic(self):
        self.seed()
        self.issue(cn="CZ99999999")
        self.refuse("does not match DIC")

    def test_playground_certificate_in_production(self):
        self.seed()
        self.issue(issuer_cn="EET CA 2 PLAYGROUND")
        self.refuse("playground certificate")

    def test_certificate_that_does_not_last_longer(self):
        self.seed(days_left=20)
        self.issue(days_after=10)
        self.refuse("does not last longer")

    def test_secrets_stay_out_of_the_stored_error(self):
        self.seed()
        data, _ = make_p12(NEW_PWD, 366)
        FakeCA.claim_result = {"pkcs12": data, "password": "wrong-pass", "certificate": {}}
        renewal.renew_certificate_if_due(self.db, NOW)
        self.assertNotIn("wrong-pass", self.config().eet_renew_last_error)


class TestAckFailure(RenewalCase):
    def test_failed_ack_still_counts_and_the_next_cycle_retries_the_ack_only(self):
        self.seed()
        new_cert = self.issue()
        FakeCA.ack_error = CAEETError(TRANSIENT, "CA EET not reachable: ConnectionError")
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual((result["status"], result["acknowledged"]), ("renewed", False))
        config = self.config()
        self.assertTrue(config.eet_cert_path.endswith(f"eet_{new_cert.serial_number:x}.p12"))
        self.assertEqual(config.eet_renew_req_id, REQ_ID)
        self.assertEqual(config.eet_renew_retry_after, (NOW + timedelta(hours=1)).isoformat())
        files = sorted(os.listdir(self.certs))

        # an hour later the active certificate is fresh, but the open request is still finished
        reset_fake(open_ids=[REQ_ID], states=[{"state": "DELIVERING"}])
        self.issue()  # a new random certificate would differ; the CA returns the same one again
        FakeCA.claim_result = {"pkcs12": open(config.eet_cert_path, "rb").read(), "password": NEW_PWD,
                               "certificate": {}}
        result = renewal.renew_certificate_if_due(self.db, NOW + timedelta(hours=1, seconds=1))
        self.assertEqual((result["status"], result["acknowledged"]), ("renewed", True))
        self.assertEqual(FakeCA.names(), ["init", "not_finished", "status", "claim", "ack"])
        self.assertIsNone(self.config().eet_renew_req_id)
        self.assertIsNone(self.config().eet_renew_last_error)
        self.assertEqual(sorted(os.listdir(self.certs)), files)  # no second file


class TestCaFailures(RenewalCase):
    def test_transient_error_changes_nothing_and_backs_off_for_an_hour(self):
        self.seed()
        FakeCA.renew_error = ("not_finished", CAEETError(TRANSIENT, "HTTP 503", 503))
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual(result["status"], "error")
        self.assertUntouched()
        config = self.config()
        self.assertEqual(config.eet_renew_retry_after, (NOW + timedelta(hours=1)).isoformat())
        reset_fake()
        self.assertEqual(renewal.renew_certificate_if_due(self.db, NOW + timedelta(minutes=30))["reason"], "backoff")
        self.assertEqual(FakeCA.calls, [])
        reset_fake()
        self.issue()
        self.assertEqual(renewal.renew_certificate_if_due(self.db, NOW + timedelta(hours=1, seconds=1))["status"],
                         "renewed")
        self.assertIsNone(self.config().eet_renew_last_error)

    def test_unauthorized_backs_off_for_a_day_and_names_the_clock(self):
        self.seed()
        FakeCA.renew_error = ("not_finished", CAEETError(UNAUTHORIZED, "HTTP 401", 401))
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertIn("clock", result["message"])
        self.assertEqual(self.config().eet_renew_retry_after, (NOW + timedelta(days=1)).isoformat())
        self.assertUntouched()

    def test_answer_that_breaks_the_spec_backs_off_for_a_day(self):
        self.seed()
        FakeCA.renew_error = ("not_finished", CAEETError(INVALID, "unexpected shape"))
        renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual(self.config().eet_renew_retry_after, (NOW + timedelta(days=1)).isoformat())

    def test_rejected_stores_the_reason_clears_the_request_and_backs_off_a_day(self):
        self.seed()
        FakeCA.states = [{"state": "REJECTED", "rejectedReason": "certificate revoked"}]
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertIn("certificate revoked", result["message"])
        config = self.config()
        self.assertIsNone(config.eet_renew_req_id)
        self.assertEqual(config.eet_renew_retry_after, (NOW + timedelta(days=1)).isoformat())
        self.assertUntouched()

    def test_unexpected_exception_is_caught(self):
        self.seed()
        FakeCA.claim_result = None  # claim returns None: "pkcs12" lookup fails
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual(result["status"], "error")
        self.assertUntouched()


class TestSkips(RenewalCase):
    def test_expired_certificate_is_not_renewed(self):
        self.seed(days_left=10)  # loads fine now, but the clock passed its end (a cached certificate in a long run)
        later = NOW + timedelta(days=11)
        for run in (renewal.renew_certificate_if_due, renewal.renew_certificate_now):
            result = run(self.db, later)
            self.assertEqual(result["reason"], "expired")
            self.assertIn("EET portal", result["message"])
        self.assertEqual(FakeCA.calls, [])

    def test_certificate_that_is_expired_at_load_is_not_renewed(self):
        self.seed(days_left=-2)  # EETCryptoManager refuses to load it
        result = renewal.renew_certificate_if_due(self.db, NOW)
        self.assertEqual(result["reason"], "no_certificate")
        self.assertIn("expired", result["message"])
        self.assertEqual(FakeCA.calls, [])

    def test_auto_renew_off_requests_nothing_but_the_button_still_works(self):
        self.seed(auto_renew=False)
        self.issue()
        self.assertEqual(renewal.renew_certificate_if_due(self.db, NOW)["reason"], "auto_renew_off")
        self.assertEqual(FakeCA.calls, [])
        self.assertEqual(renewal.renew_certificate_now(self.db, NOW)["status"], "renewed")

    def test_playground_requests_nothing_even_from_the_button(self):
        self.seed(environment="playground")
        for run in (renewal.renew_certificate_if_due, renewal.renew_certificate_now):
            self.assertEqual(run(self.db, NOW)["reason"], "not_production")
        self.assertEqual(FakeCA.calls, [])

    def test_eet_off_requests_nothing(self):
        self.seed(enabled=False)
        self.assertEqual(renewal.renew_certificate_if_due(self.db, NOW)["reason"], "eet_disabled")
        self.assertEqual(FakeCA.calls, [])

    def test_button_renews_a_certificate_that_is_not_due_and_ignores_the_back_off(self):
        self.seed(days_left=200, eet_renew_retry_after=(NOW + timedelta(days=1)).isoformat())
        self.issue()
        self.assertEqual(renewal.renew_certificate_now(self.db, NOW)["status"], "renewed")

    def test_second_run_while_one_is_running_is_refused(self):
        self.seed()
        renewal._run_lock.acquire()
        try:
            self.assertEqual(renewal.renew_certificate_now(self.db, NOW)["status"], "busy")
        finally:
            renewal._run_lock.release()

    def test_no_certificate_loaded(self):
        self.seed()
        config = self.config()
        config.eet_cert_path = os.path.join(self.certs, "missing.p12")
        self.db.commit()
        self.assertEqual(renewal.renew_certificate_if_due(self.db, NOW)["reason"], "no_certificate")


class TestStatusAndEndpoint(RenewalCase):
    def state(self, **seed):
        config = self.seed(**seed)
        crypto = EETCryptoManager(self.old_path, OLD_PWD)
        return renewal.renewal_status(config, crypto, NOW)["state"]

    def test_states(self):
        self.assertEqual(self.state(days_left=200), "ok")
        self.db.query(StoreConfigModel).delete(); self.db.commit()
        self.assertEqual(self.state(days_left=10), "due")
        self.db.query(StoreConfigModel).delete(); self.db.commit()
        self.assertEqual(self.state(days_left=10, eet_renew_last_error="HTTP 503"), "error")
        self.db.query(StoreConfigModel).delete(); self.db.commit()
        self.assertEqual(self.state(days_left=10, eet_renew_req_id=REQ_ID), "pending")
        self.db.query(StoreConfigModel).delete(); self.db.commit()
        self.assertEqual(self.state(days_left=-1), "no_certificate")
        self.db.query(StoreConfigModel).delete(); self.db.commit()
        self.assertEqual(self.state(environment="playground"), "not_applicable")

    def test_status_endpoint_returns_the_renewal_block(self):
        self.seed(days_left=10)
        body = self.client.get("/api/v1/eet/status").json()
        self.assertEqual(body["renewal"]["state"], "due")
        self.assertIs(body["renewal"]["auto_renew"], True)
        self.assertIn(body["renewal"]["days_left"], (9, 10))

    def test_uploading_a_certificate_clears_the_old_renewal_error(self):
        self.seed(days_left=200, eet_renew_last_error="HTTP 503",
                  eet_renew_retry_after=(NOW + timedelta(days=1)).isoformat())
        data, _ = make_p12(NEW_PWD, 300)
        with patch("routers.eet.CERTS_DIR", self.certs):
            reply = self.client.post("/api/v1/eet/upload-cert", data={"password": NEW_PWD, "environment": "production"},
                                     files={"file": ("new.p12", data)})
        self.assertEqual(reply.status_code, 200, reply.text)
        config = self.config()
        self.assertIsNone(config.eet_renew_last_error)
        self.assertIsNone(config.eet_renew_retry_after)

    def test_renew_endpoint_runs_the_renewal(self):
        self.seed()
        self.issue()
        body = self.client.post("/api/v1/eet/renew-cert").json()
        self.assertEqual(body["status"], "renewed")

    def test_renew_endpoint_in_playground_says_it_does_not_apply(self):
        self.seed(environment="playground")
        body = self.client.post("/api/v1/eet/renew-cert").json()
        self.assertEqual(body["reason"], "not_production")

    def test_auto_renew_switch_is_stored_through_the_config_api(self):
        self.seed()
        self.assertTrue(self.client.get("/api/v1/config").json()["eetAutoRenew"])
        self.client.post("/api/v1/config", json={"eetAutoRenew": False})
        self.assertFalse(self.client.get("/api/v1/config").json()["eetAutoRenew"])
        self.assertIs(self.config().eet_auto_renew, False)


class TestDaemonLoop(unittest.TestCase):
    def test_loop_runs_the_renewal_cycle_after_the_resend_and_survives_its_errors(self):
        order = []

        class Stop(Exception):
            pass

        with patch.object(eet_daemon, "resend_pending_offline_sales", lambda: order.append("resend")), \
             patch.object(eet_daemon, "renew_certificate_cycle",
                          MagicMock(side_effect=lambda: (order.append("renew"), 1 / 0))), \
             patch.object(eet_daemon.time, "sleep", MagicMock(side_effect=Stop)):
            with self.assertRaises(Stop):
                eet_daemon.run_eet_resend_loop(1)
        self.assertEqual(order, ["resend", "renew"])


if __name__ == "__main__":
    unittest.main()
