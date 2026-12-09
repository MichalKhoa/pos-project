import os
import uuid
import shutil
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import Optional
from database import get_db
from models import StoreConfigModel, SaleModel, EetAuditLogModel
from services.eet_renewal import renew_certificate_now, renewal_status
from services.eet_service import EET_ENVIRONMENTS, CzechEETService, deadline_level, install_certificate

router = APIRouter(prefix="/api/v1/eet", tags=["EET 2.0 Fiscalization"])
eet_service = CzechEETService()

try:
    from paths import CERTS_DIR
except ImportError:
    CERTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "certs")
    os.makedirs(CERTS_DIR, exist_ok=True)



@router.get("/status")
def get_eet_status(db: Session = Depends(get_db)):
    """Returns current EET configuration, certificate validity, and pending offline transactions count."""
    config = db.query(StoreConfigModel).first()
    if not config:
        config = StoreConfigModel()
        db.add(config)
        db.commit()
        db.refresh(config)

    cert_path = config.eet_cert_path or ""
    cert_pwd = config.get_decrypted_cert_password() if config else ""

    crypto_mgr = eet_service.get_crypto_manager(cert_path, cert_pwd)
    cert_info = crypto_mgr.get_certificate_info()

    eet_enabled = config.eet_enabled if config and config.eet_enabled is not None else False

    pending_count = 0
    rejected_count = 0
    oldest_pending = None
    if eet_enabled:
        pending = db.query(SaleModel).filter(SaleModel.eet_status == "OFFLINE_PENDING")
        pending_count = pending.count()
        oldest_pending = pending.with_entities(func.min(SaleModel.timestamp)).scalar()
        rejected_count = db.query(SaleModel).filter(SaleModel.eet_status == "ERROR").count()

    return {
        "eet_enabled": eet_enabled,
        "environment": config.eet_environment or "playground",
        "eic_popl": config.dic or "",
        "dic": config.dic or "",
        "id_jednotky": config.id_provozovny or "",
        "id_provozovny": config.id_provozovny or "",
        "id_pokl": config.id_pokl or "",
        "cert_path": cert_path,
        "certificate": cert_info,
        "pending_offline_sales": pending_count,
        "rejected_sales": rejected_count,
        "oldest_pending_at": oldest_pending.isoformat() if oldest_pending else None,
        "deadline_level": deadline_level(oldest_pending),
        "renewal": renewal_status(config, crypto_mgr),
    }


@router.post("/verify")
def verify_eet_connection(db: Session = Depends(get_db)):
    """Runs EET verification test (overeni = true) against Financial Administration SOAP Endpoint."""
    config = db.query(StoreConfigModel).first()
    store_dict = {
        "eic_popl": config.dic if config else "",
        "dic": config.dic if config else "",
        "id_jednotky": config.id_provozovny if config else "",
        "id_provozovny": config.id_provozovny if config else "",
        "id_pokl": config.id_pokl if config else "",
        "eet_cert_path": config.eet_cert_path if config else "",
        "eet_cert_password": config.get_decrypted_cert_password() if config else "",
        "eet_environment": config.eet_environment if config else "playground"
    }

    res = eet_service.verify_eet_connection(store_dict)
    return res


@router.post("/upload-cert")
def upload_eet_certificate(
    file: UploadFile = File(...),
    password: str = Form(""),
    environment: str = Form("playground"),
    db: Session = Depends(get_db)
):
    """Uploads a PKCS#12 (.p12) merchant certificate and updates store config."""
    if environment not in EET_ENVIRONMENTS:
        raise HTTPException(status_code=422, detail=f"Neznámé prostředí EET: {environment!r} (playground nebo production)")
    safe_filename = os.path.basename(file.filename or "")
    if not safe_filename or not safe_filename.lower().endswith((".p12", ".pfx")):
        raise HTTPException(status_code=400, detail="Soubor musí mít příponu .p12 nebo .pfx")

    MAX_CERT_SIZE = 2 * 1024 * 1024  # 2 MB max size limit
    contents = file.file.read(MAX_CERT_SIZE + 1)
    if len(contents) > MAX_CERT_SIZE:
        raise HTTPException(status_code=413, detail="Soubor certifikátu je příliš velký (max 2 MB).")

    # Audit H5: a file that fails to load never replaces the active certificate
    save_path, cert_info = install_certificate(contents, safe_filename, password, CERTS_DIR)
    if save_path is None:
        raise HTTPException(
            status_code=400,
            detail="Nepodařilo se načíst certifikát. Zkontrolujte prosím přístupové heslo k souboru .p12."
        )

    # Update DB Store Config
    config = db.query(StoreConfigModel).first()
    if not config:
        config = StoreConfigModel()
        db.add(config)

    config.eet_cert_path = save_path
    config.set_encrypted_cert_password(password)
    config.eet_environment = environment
    config.eet_renew_last_error = None  # an error about the replaced certificate no longer applies
    config.eet_renew_retry_after = None
    db.commit()
    db.refresh(config)

    return {
        "status": "SUCCESS",
        "message": "Certifikát byl úspěšně nahrán a ověřen.",
        "certificate": cert_info
    }


@router.post("/renew-cert")
def renew_eet_certificate(db: Session = Depends(get_db)):
    """Renews the certificate through the CA now (technician button). Production only."""
    return renew_certificate_now(db)


@router.post("/process-queue")
def process_offline_queue(db: Session = Depends(get_db)):
    """Flushes offline transaction queue and resends pending sales to EET."""
    config = db.query(StoreConfigModel).first()
    if config and not config.eet_enabled:
        return {"processed": 0, "status": "EET_DISABLED", "message": "EET evidování je v nastavení vypnuto."}

    # One resend path for daemon, queue and shutdown, so every resend repeats the first message (audit C3, H4)
    from services.eet_resend_daemon import resend_pending_offline_sales
    processed_count = resend_pending_offline_sales()
    if processed_count is None:
        return {"status": "BUSY", "processed_count": 0}
    return {"status": "SUCCESS", "processed_count": processed_count}


@router.get("/audit-logs")
def get_eet_audit_logs(limit: int = 100, db: Session = Depends(get_db)):
    """Fetch audit history for fiscal verification."""
    from models import EetAuditLogModel
    logs = db.query(EetAuditLogModel).order_by(EetAuditLogModel.id.desc()).limit(limit).all()
    return {
        "status": "SUCCESS",
        "count": len(logs),
        "logs": [
            {
                "id": l.id,
                "sale_id": l.sale_id,
                "timestamp": l.timestamp.isoformat() if l.timestamp else None,
                "action": l.action,
                "status": l.status,
                "bkp": l.bkp,
                "fik": l.fik,
                "error_message": l.error_message
            }
            for l in logs
        ]
    }


@router.get("/offline-queue")
def get_offline_queue(db: Session = Depends(get_db)):
    """List all pending offline sales requiring EET resend."""
    pending_sales = db.query(SaleModel).filter(
        (SaleModel.is_sent_to_eet == False) | (SaleModel.eet_status == "OFFLINE_PENDING")
    ).all()
    # Latest EET message per sale, so a rejected sale shows why (audit H2)
    last_error = {}
    if pending_sales:
        logs = db.query(EetAuditLogModel).filter(
            EetAuditLogModel.sale_id.in_([s.id for s in pending_sales])
        ).order_by(EetAuditLogModel.id.desc()).all()
        for log in logs:
            last_error.setdefault(log.sale_id, log.error_message)
    return {
        "status": "SUCCESS",
        "count": len(pending_sales),
        "sales": [
            {
                "id": s.id,
                "receipt_number": s.receipt_number,
                "timestamp": s.timestamp.isoformat() if s.timestamp else None,
                "total_amount": s.total_amount,
                "eet_status": s.eet_status,
                "eet_retry_count": s.eet_retry_count or 0,
                "bkp_code": s.bkp_code,
                "pkp_code": s.pkp_code,
                "eet_error": last_error.get(s.id)
            }
            for s in pending_sales
        ]
    }


@router.post("/force-resend")
def force_resend_offline_queue(include_rejected: bool = False, db: Session = Depends(get_db)):
    """Manual trigger to flush offline EET queue immediately.

    include_rejected=true puts every rejected (ERROR) sale back in the queue first,
    for use after the store config has been fixed (audit H2).
    """
    from services.eet_resend_daemon import resend_pending_offline_sales
    if include_rejected:
        db.query(SaleModel).filter(SaleModel.eet_status == "ERROR").update(
            {SaleModel.eet_status: "OFFLINE_PENDING"}, synchronize_session=False
        )
        db.commit()
    processed_count = resend_pending_offline_sales()
    if processed_count is None:
        return {
            "status": "BUSY",
            "message": "Odesílání na EET již probíhá.",
            "processed_count": 0
        }
    return {
        "status": "SUCCESS",
        "message": f"Okamžité odeslání dokončeno. Zpracováno sales: {processed_count}",
        "processed_count": processed_count
    }
