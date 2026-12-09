import time
import logging
import threading
from datetime import datetime, timezone
from database import SessionLocal
from models import SaleModel, StoreConfigModel, EetAuditLogModel
from services.eet_renewal import renew_certificate_if_due
from services.eet_service import CzechEETService, audit_message, eet_amount, was_refused

logger = logging.getLogger("pos-eet-resend-daemon")
eet_service = CzechEETService()

_daemon_started = False
_daemon_lock = threading.Lock()
# Audit H3: one sender at a time (daemon, /process-queue, /force-resend, shutdown flush)
_send_lock = threading.Lock()


def resend_pending_offline_sales():
    """Queries pending offline sales and attempts submission to Financial Administration API.

    Returns the number of sales confirmed, or None when another sender holds the lock.
    """
    if not _send_lock.acquire(blocking=False):
        logger.info("EET Resend Daemon: another sender is running, skipping this call")
        return None
    try:
        return _resend_batch()
    finally:
        _send_lock.release()


BATCH_SIZE = 20


def _pending_query(db):
    # Audit H2: ERROR is terminal (EET rejected the message), so only pending rows are sent
    return db.query(SaleModel).filter(SaleModel.eet_status == "OFFLINE_PENDING")


def _pending_pages(db, handled):
    """Yields pending sales oldest first, a page at a time, skipping the ids already handled.

    Issue #0023: a sale refused before sending (CERT: or CONFIG:) stays pending, so without
    the skip 20 of them at the head of the queue would hide every newer sale.
    """
    while True:
        query = _pending_query(db)
        if handled:
            query = query.filter(~SaleModel.id.in_(handled))
        page = query.order_by(SaleModel.timestamp.asc()).limit(BATCH_SIZE).all()
        if not page:
            return
        yield from page


def _last_retry_message(db, sale_id):
    row = db.query(EetAuditLogModel).filter(
        EetAuditLogModel.sale_id == sale_id, EetAuditLogModel.action == "RETRY_SEND"
    ).order_by(EetAuditLogModel.id.desc()).first()
    return row.error_message if row else None


def _resend_batch():
    db = SessionLocal()
    try:
        config = db.query(StoreConfigModel).first()
        if not config or not config.eet_enabled:
            return 0

        pending_count = _pending_query(db).count()
        if not pending_count:
            return 0

        logger.info(f"EET Resend Daemon: Processing {pending_count} pending offline sales...")

        if not config.dic:
            logger.error("EET Resend Daemon: Missing DIC in store config")
            raise ValueError("Missing DIC configuration (dic required for EET)")

        store_dict = {
            "eic_popl": config.dic,
            "dic": config.dic,
            "id_jednotky": config.id_provozovny or "",
            "id_provozovny": config.id_provozovny or "",
            "id_pokl": config.id_pokl or "",
            "eet_cert_path": config.eet_cert_path or "",
            "eet_cert_password": config.get_decrypted_cert_password() if config else "",
            "eet_environment": config.eet_environment or "playground",
        }

        processed_count = 0
        consecutive_errors = 0

        handled = set()
        for sale in _pending_pages(db, handled):
            handled.add(sale.id)
            # Audit C3: rebuild exactly what the first attempt sent, from the stored fields,
            # including the identity; rows from older builds fall back to the config.
            sale_store = {
                **store_dict,
                "eic_popl": sale.eic_popl or store_dict["eic_popl"],
                "dic": sale.eic_popl or store_dict["dic"],
                "id_jednotky": sale.id_provozovny or store_dict["id_jednotky"],
                "id_provozovny": sale.id_provozovny or store_dict["id_provozovny"],
                "id_pokl": sale.id_pokl or store_dict["id_pokl"],
            }
            sale_data = {
                "receiptNumber": sale.receipt_number,
                "totalAmount": eet_amount(sale.total_amount, sale.cash_rounding),
                "timestamp": sale.timestamp,
            }

            try:
                res = eet_service.sign_and_submit_sale(
                    sale_data, sale_store, prvni_zaslani=(sale.eet_retry_count or 0) == 0
                )
                # eet_retry_count counts real sends; a CERT: or CONFIG: refusal sent nothing
                refused = was_refused(res)
                if not refused:
                    sale.eet_retry_count = (sale.eet_retry_count or 0) + 1
                status_code = res.get("eet_status", "EVD_OK")
                fik = res.get("fik")
                bkp = res.get("bkp")

                if status_code == "EVD_OK" and fik:
                    sale.fik_code = fik
                    sale.bkp_code = bkp
                    sale.pkp_code = res.get("pkp")
                    sale.eet_status = "EVD_OK"
                    sale.is_sent_to_eet = True
                    consecutive_errors = 0
                    processed_count += 1
                elif status_code == "ERROR":
                    # Rejected by EET: terminal, leaves the queue. The server answered, so no back-off.
                    sale.eet_status = "ERROR"
                    consecutive_errors = 0
                else:
                    sale.eet_status = "OFFLINE_PENDING"
                    # Back off only after real sends fail. A refusal costs no network time,
                    # and one sale stored under an old DIC must not hold back the newer ones.
                    if not refused:
                        consecutive_errors += 1

                # Record audit log entry
                audit_log = EetAuditLogModel(
                    sale_id=sale.id,
                    timestamp=datetime.now(timezone.utc),
                    action="RETRY_SEND",
                    status=sale.eet_status,
                    bkp=bkp,
                    fik=fik,
                    error_message=audit_message(res)
                )
                # A refused sale gets one audit row per reason, not one per cycle
                if not (refused and _last_retry_message(db, sale.id) == audit_log.error_message):
                    db.add(audit_log)

                # Back off if server is unreachable
                if consecutive_errors >= 3:
                    logger.warning("EET Resend Daemon: 3 consecutive submission failures. Pausing batch until next cycle.")
                    break

            except Exception as ex:
                logger.error(f"EET Resend Daemon error processing sale #{sale.receipt_number}: {ex}")
                sale.eet_status = "OFFLINE_PENDING"
                consecutive_errors += 1
                audit_log = EetAuditLogModel(
                    sale_id=sale.id,
                    timestamp=datetime.now(timezone.utc),
                    action="RETRY_SEND",
                    status="ERROR",
                    bkp=sale.bkp_code,
                    error_message=str(ex)
                )
                db.add(audit_log)
                if consecutive_errors >= 3:
                    logger.warning("EET Resend Daemon: 3 consecutive network exceptions. Pausing batch.")
                    break

        db.commit()
        return processed_count

    except Exception as e:
        logger.error(f"EET Resend Daemon error in resend_pending_offline_sales: {e}")
        db.rollback()
        raise
    finally:
        db.close()


def renew_certificate_cycle():
    """Renews the EET certificate when due. Own session, and not under _send_lock: it waits on the CA."""
    db = SessionLocal()
    try:
        return renew_certificate_if_due(db)
    finally:
        db.close()


def run_eet_resend_loop(interval_seconds: int = 60):
    """Infinite loop for resending offline sales every interval_seconds."""
    logger.info(f"EET Resend Daemon loop started (interval: {interval_seconds}s)")
    while True:
        try:
            resend_pending_offline_sales()
        except Exception as e:
            logger.error(f"Error in EET resend loop cycle: {e}")
        try:
            renew_certificate_cycle()
        except Exception as e:
            logger.error(f"Error in EET certificate renewal cycle: {e}")
        time.sleep(interval_seconds)


def start_eet_resend_daemon():
    """Launches the background EET retry daemon thread if not already running."""
    global _daemon_started
    with _daemon_lock:
        if not _daemon_started:
            t = threading.Thread(target=run_eet_resend_loop, daemon=True, name="eet-resend-daemon")
            t.start()
            _daemon_started = True
            logger.info("EET Resend Daemon thread initialized.")
