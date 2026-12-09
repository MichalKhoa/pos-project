"""Renews the EET certificate by itself before it expires (docs/plans/EET_CERT_RENEWAL_PLAN.md).

The flow talks to the CA through services.eet_ca_client and runs in production only. A failed
renewal never touches the active certificate: the new file is checked on a temp name, written
as eet_<serial>.p12, and only then does the config point to it. The CA is told (ack) last.

`eet_renew_req_id` is set while a CA request is open (still in process, or downloaded and
installed but not yet acknowledged). A cycle with it set resumes that request, even when the
certificate is no longer due.
"""
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from models import StoreConfigModel
from services.eet_ca_client import (
    CAEETClient, CAEETError, INVALID, NOT_FOUND, UNAUTHORIZED,
)
from services.eet_crypto import EETCryptoManager
from services.eet_service import CzechEETService

try:
    from paths import CERTS_DIR
except ImportError:
    CERTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "certs")

logger = logging.getLogger("pos-eet-renewal")
eet_service = CzechEETService()  # certificate cache, so the 60 s daemon cycle does not reload the file

RENEW_BEFORE_DAYS = 21
POLL_BUDGET_SECONDS = 60      # most we wait for the CA in one run; the next cycle resumes
MAX_POLL_WAIT_SECONDS = 30
DEFAULT_POLL_WAIT_SECONDS = 5
HOURLY = 3600
DAILY = 86400
PENDING_RETRY_SECONDS = 300   # request still in process at the CA

_sleep = time.sleep  # tests replace it
_run_lock = threading.Lock()  # one renewal at a time: the daemon and the button must not open two requests


class RenewalError(Exception):
    def __init__(self, message: str, retry_seconds: int = HOURLY, clear_request: bool = False):
        super().__init__(message)
        self.retry_seconds = retry_seconds
        self.clear_request = clear_request


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat()


def _parse(value: Optional[str]) -> Optional[datetime]:
    try:
        moment = datetime.fromisoformat(value) if value else None
    except ValueError:
        return None
    if moment is not None and moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def _result(status: str, message: str = "", **extra) -> Dict[str, Any]:
    return {"status": status, "message": message, **extra}


def renewal_status(config: StoreConfigModel, crypto: EETCryptoManager,
                   now: Optional[datetime] = None) -> Dict[str, Any]:
    """What /eet/status shows about renewal. state: not_applicable, no_certificate, expired, pending, error, due, ok."""
    now = now or datetime.now(timezone.utc)
    days_left = None
    if crypto.certificate is not None:
        days_left = (crypto.certificate.not_valid_after_utc - now).days
    if (config.eet_environment or "playground") != "production":
        state = "not_applicable"
    elif crypto.certificate is None:
        state = "no_certificate"
    elif crypto.certificate.not_valid_after_utc <= now:
        state = "expired"
    elif config.eet_renew_req_id:
        state = "pending"
    elif config.eet_renew_last_error:
        state = "error"
    elif days_left <= RENEW_BEFORE_DAYS:
        state = "due"
    else:
        state = "ok"
    return {
        "state": state,
        "auto_renew": config.eet_auto_renew is not False,
        "days_left": days_left,
        "last_attempt_at": config.eet_renew_last_attempt_at,
        "last_error": config.eet_renew_last_error,
        "renewed_at": config.eet_renewed_at,
        "request_open": bool(config.eet_renew_req_id),
        "load_error": crypto.load_error if crypto.certificate is None else None,
    }


def renew_certificate_if_due(db, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Daemon entry: renews when the certificate has at most 21 days left, respecting the back-off."""
    return _renew(db, now, force=False)


def renew_certificate_now(db, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Technician button: renews now, whatever the days left, the auto-renew switch and the back-off."""
    return _renew(db, now, force=True)


def _renew(db, now: Optional[datetime], force: bool) -> Dict[str, Any]:
    if not _run_lock.acquire(blocking=False):
        return _result("busy", "A renewal is already running.")
    try:
        return _renew_locked(db, now or datetime.now(timezone.utc), force)
    finally:
        _run_lock.release()


def _renew_locked(db, now: datetime, force: bool) -> Dict[str, Any]:
    config = db.query(StoreConfigModel).first()
    if config is None or not config.eet_enabled:
        return _result("skipped", "EET is off.", reason="eet_disabled")
    environment = config.eet_environment or "playground"
    if environment != "production":
        return _result("skipped", "Renewal through the CA API applies to production only.", reason="not_production")
    if not force and config.eet_auto_renew is False:
        return _result("skipped", "Auto-renew is off.", reason="auto_renew_off")

    crypto = eet_service.get_crypto_manager(config.eet_cert_path or "", config.get_decrypted_cert_password())
    if crypto.certificate is None:
        return _result("skipped", crypto.load_error or "No certificate loaded.", reason="no_certificate")
    if crypto.certificate.not_valid_after_utc <= now:
        return _result("skipped", "Certificate expired. The CA does not renew it: issue a new one in the EET portal.",
                       reason="expired")

    open_request = config.eet_renew_req_id
    due = force or crypto.certificate.not_valid_after_utc - now <= timedelta(days=RENEW_BEFORE_DAYS)
    if not due and not open_request:
        return _result("skipped", "Certificate is not due.", reason="not_due")
    retry_after = _parse(config.eet_renew_retry_after)
    if not force and retry_after is not None and retry_after > now:
        return _result("skipped", "Waiting before the next attempt.", reason="backoff")

    config.eet_renew_last_attempt_at = _iso(now)
    db.commit()
    try:
        return _run_request(db, config, crypto, environment, now, due)
    except CAEETError as e:
        # 401 (certificate refused) and an answer that breaks the spec do not fix themselves within the hour
        retry = DAILY if e.kind in (UNAUTHORIZED, INVALID) else HOURLY
        text = str(e) + (" (check the system clock too)" if e.kind == UNAUTHORIZED else "")
        return _fail(db, config, now, text, retry, clear_request=e.kind == NOT_FOUND)
    except RenewalError as e:
        return _fail(db, config, now, str(e), e.retry_seconds, e.clear_request)
    except Exception as e:  # never let the daemon thread die on a renewal bug
        logger.exception("EET certificate renewal crashed")
        return _fail(db, config, now, f"unexpected error: {type(e).__name__}", HOURLY)


def _fail(db, config, now: datetime, message: str, retry_seconds: int, clear_request: bool = False) -> Dict[str, Any]:
    logger.warning("EET certificate renewal failed: %s", message)
    db.rollback()
    config.eet_renew_last_error = message[:500]
    config.eet_renew_retry_after = _iso(now + timedelta(seconds=retry_seconds))
    if clear_request:
        config.eet_renew_req_id = None
    db.commit()
    return _result("error", message)


def _run_request(db, config, crypto, environment: str, now: datetime, due: bool) -> Dict[str, Any]:
    client = CAEETClient(crypto, environment)
    stored = config.eet_renew_req_id
    open_ids = client.not_finished()
    req_id = stored if stored in open_ids else (open_ids[0] if open_ids else None)
    if req_id is None:
        config.eet_renew_req_id = None  # an old request is finished or gone at the CA
        if not due:
            db.commit()
            return _result("skipped", "Certificate is not due.", reason="not_due")
        req_id = client.request_renew()
    config.eet_renew_req_id = req_id
    db.commit()

    state = _wait_until_issued(client, req_id)
    if state == "INPROCESS":
        config.eet_renew_last_error = None
        config.eet_renew_retry_after = _iso(now + timedelta(seconds=PENDING_RETRY_SECONDS))
        db.commit()
        return _result("pending", "The CA is still processing the request.", request_id=req_id)
    if state == "FINISHED":
        config.eet_renew_req_id = None
        db.commit()
        return _result("skipped", "The request is finished already.", reason="finished")

    claimed = client.claim(req_id)
    installed = _install(config, crypto, claimed, environment)
    if installed:
        config.eet_cert_path = installed
        config.set_encrypted_cert_password(claimed["password"])
        config.eet_renewed_at = _iso(now)
    config.eet_renew_last_error = None
    config.eet_renew_retry_after = None
    db.commit()  # the new file is the active certificate from here on

    try:
        client.ack(req_id)
    except CAEETError as e:
        # installed already: keep the request id so the next cycle retries the ack only
        config.eet_renew_last_error = f"certificate installed, the CA was not told: {e}"[:500]
        config.eet_renew_retry_after = _iso(now + timedelta(seconds=HOURLY))
        db.commit()
        logger.warning("EET certificate renewal: ack failed: %s", e)
        return _result("renewed", config.eet_renew_last_error, installed=bool(installed), acknowledged=False)
    config.eet_renew_req_id = None
    db.commit()
    logger.info("EET certificate renewed")
    return _result("renewed", "Certificate renewed.", installed=bool(installed), acknowledged=True)


def _wait_until_issued(client: CAEETClient, req_id: str) -> str:
    """Polls the status until the CA has issued the certificate. Returns the last state seen."""
    waited = 0
    while True:
        answer = client.status(req_id)
        state = answer["state"]
        if state == "REJECTED":
            reason = str(answer.get("rejectedReason") or "no reason given")[:200]
            raise RenewalError(f"CA rejected the renewal: {reason}", DAILY, clear_request=True)
        if state != "INPROCESS":
            return state
        try:
            wait = int(answer.get("pollAfterSeconds") or DEFAULT_POLL_WAIT_SECONDS)
        except (TypeError, ValueError):
            wait = DEFAULT_POLL_WAIT_SECONDS
        wait = max(1, min(wait, MAX_POLL_WAIT_SECONDS))
        if waited + wait > POLL_BUDGET_SECONDS:
            return state
        _sleep(wait)
        waited += wait


def _install(config, current: EETCryptoManager, claimed: Dict[str, Any], environment: str) -> Optional[str]:
    """Checks the downloaded file and writes it as eet_<serial>.p12. Returns the path, or None
    when the active certificate is that very certificate (a repeated ack after an installed renewal)."""
    certs_dir = CERTS_DIR
    os.makedirs(certs_dir, exist_ok=True)
    tmp_path = os.path.join(certs_dir, ".eet_renew.download")
    try:
        with open(tmp_path, "wb") as f:
            f.write(claimed["pkcs12"])
        os.chmod(tmp_path, 0o600)  # holds a private key
        new = EETCryptoManager(tmp_path, claimed["password"])
        if new.certificate is None:
            raise RenewalError(f"downloaded certificate does not load: {new.load_error}", DAILY)
        problem = new.certificate_problem(config.dic or "", environment)
        if problem:
            raise RenewalError(f"downloaded certificate refused: {problem}", DAILY)
        if new.certificate.serial_number == current.certificate.serial_number:
            return None
        if new.certificate.not_valid_after_utc <= current.certificate.not_valid_after_utc:
            raise RenewalError("downloaded certificate does not last longer than the active one", DAILY)
        final_path = os.path.join(certs_dir, f"eet_{new.certificate.serial_number:x}.p12")
        os.replace(tmp_path, final_path)
        return final_path
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
