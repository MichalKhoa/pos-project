import logging
import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple
from services.eet_crypto import EETCryptoManager
from services.eet_soap import EET_ENVIRONMENTS, EETSoapClient
from services.store_identity import eet_identity_problem, porad_cis_problem

logger = logging.getLogger("pos-eet-service")

# CA EET REST API (OpenAPI 3.1, JWT Bearer RS256 for automated certificate renewal - updated 30.09.2026)
CA_EET_URLS = {
    "test": "https://ca.test.caeet.gov.cz/api",
    "zkus": "https://ca.zkus.caeet.gov.cz/api",
    "playground": "https://ca.test.caeet.gov.cz/api",
    "production": "https://ca.caeet.gov.cz/api",
}


# Errors that mean nothing was sent: the attempt does not count as a send and does not back off.
# VALIDATION: is also terminal (eet_status ERROR): the stored sale can never be sent as it is.
REFUSAL_PREFIXES = ("CERT:", "CONFIG:", "VALIDATION:")

# XSD CastkaType: at most 8 digits before the decimal point
MAX_EET_AMOUNT = 100_000_000


def was_refused(eet_res: Dict[str, Any]) -> bool:
    return str(eet_res.get("error") or "").startswith(REFUSAL_PREFIXES)


def install_certificate(contents: bytes, filename: str, password: str,
                        certs_dir: str) -> Tuple[Optional[str], Dict[str, Any]]:
    """Audit H5: load an uploaded certificate before it replaces the file of the same name.

    Returns (path, certificate info). On failure the path is None, the active file is
    untouched, and the info carries the load error.
    """
    final_path = os.path.join(certs_dir, filename)
    tmp_path = os.path.join(certs_dir, f".{filename}.upload")
    with open(tmp_path, "wb") as f:
        f.write(contents)
    mgr = EETCryptoManager(tmp_path, password)
    if mgr.certificate is None:
        os.remove(tmp_path)
        return None, {"loaded": False, "error": mgr.load_error}
    os.replace(tmp_path, final_path)
    return final_path, mgr.get_certificate_info()


def eet_dat_trzby(dt: datetime) -> str:
    """EET dat_trzby in UTC. A naive value is UTC already (how SQLite returns sales.timestamp)."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def audit_message(res: Dict[str, Any]) -> Optional[str]:
    """Text for an audit row: the error of a failed send, or the Varovani warnings of an accepted one."""
    return res.get("error") or "; ".join(res.get("warnings") or []) or None


DEADLINE_WARN_HOURS = 24
DEADLINE_CRITICAL_HOURS = 44  # EET 2.0 allows 48 h from the sale to register it


def deadline_level(oldest_pending_at: Optional[datetime], now: Optional[datetime] = None) -> str:
    """ok, warn (from 24 h) or critical (from 44 h) by the age of the oldest sale not yet registered (audit M3)."""
    if oldest_pending_at is None:
        return "ok"
    if oldest_pending_at.tzinfo is None:  # SQLite returns sales.timestamp as naive UTC
        oldest_pending_at = oldest_pending_at.replace(tzinfo=timezone.utc)
    age_hours = ((now or datetime.now(timezone.utc)) - oldest_pending_at).total_seconds() / 3600
    if age_hours >= DEADLINE_CRITICAL_HOURS:
        return "critical"
    return "warn" if age_hours >= DEADLINE_WARN_HOURS else "ok"


def eet_amount(total_amount, cash_rounding) -> float:
    """EET celk_trzba: the amount the customer paid, exact total plus cash rounding (audit C3)."""
    from services.security_utils import round_currency
    return round_currency(float(total_amount or 0) + float(cash_rounding or 0))


class CzechEETService:
    """
    EET 2.0 (v4.1 API) Complete Fiscalization Service.
    Handles cryptographic signing (PKP/BKP), SOAP server communication,
    verification mode, and offline queue resending.
    """

    def __init__(self):
        self.crypto_managers = {}

    def get_crypto_manager(self, cert_path: str = "", cert_password: str = "") -> EETCryptoManager:
        """Returns the EETCryptoManager for this certificate file.

        Audit H5: the cache key includes the file's stat, so a renewed file with the same
        name and password is loaded again. A certificate that failed to load is not cached.
        """
        try:
            st = os.stat(cert_path)
            file_id = (st.st_mtime_ns, st.st_ino, st.st_size)
        except OSError:
            file_id = None
        cache_key = (cert_path, cert_password, file_id)
        mgr = self.crypto_managers.get(cache_key)
        if mgr is None:
            mgr = EETCryptoManager(cert_path, cert_password)
            if mgr.certificate is not None:
                # A renewed file replaces the old entry, so the old private key is not kept
                self.crypto_managers = {k: v for k, v in self.crypto_managers.items() if k[0] != cert_path}
                self.crypto_managers[cache_key] = mgr
        return mgr

    def sign_and_submit_sale(
        self, sale_data: Dict[str, Any], store_config: Dict[str, Any], *, prvni_zaslani: bool
    ) -> Dict[str, Any]:
        """
        Calculates PKP & BKP codes, formats EET v4.1 XML message,
        and submits to Financial Administration API (or stores offline).
        prvni_zaslani is False for every send after the first real one (audit C3).
        """
        eic_popl = store_config.get("eic_popl") or store_config.get("dic")
        if not eic_popl:
            raise ValueError("Missing DIC configuration (eic_popl or dic required for EET)")
        id_jednotky = str(store_config.get("id_jednotky") or store_config.get("id_provozovny") or "")
        id_pokl = str(store_config.get("id_pokl") or "")
        cert_path = store_config.get("eet_cert_path") or ""
        cert_password = store_config.get("eet_cert_password") or ""
        environment = store_config.get("eet_environment") or "playground"

        current_year = datetime.now(timezone.utc).strftime("%Y")
        receipt_number = sale_data.get("receiptNumber") or sale_data.get("receipt_number") or f"{current_year}-000001"
        total_amount = float(sale_data.get("totalAmount") or sale_data.get("total_amount") or 0.0)

        # Callers pass the stored datetime so every attempt computes the same dat_trzby (audit C3)
        ts_dt = sale_data.get("timestamp")
        if not isinstance(ts_dt, datetime):
            from services.security_utils import parse_iso_timestamp
            ts_dt = parse_iso_timestamp(ts_dt)
        dat_trzby = eet_dat_trzby(ts_dt)

        # Audit H6: an unknown environment is refused before anything is signed or sent
        try:
            soap_client = EETSoapClient(environment=environment)
        except ValueError as e:
            logger.error(f"EET not sent for receipt {receipt_number}: {e}")
            return {
                "pok": None,
                "fik": None,
                "bkp": None,
                "pkp": None,
                "eet_status": "OFFLINE_PENDING",
                "is_sent_to_eet": False,
                "error": f"CONFIG: {e}",
            }

        # 1. Cryptographic PKP & BKP Calculation, only with a valid certificate that matches the DIC (audit C2)
        crypto_mgr = self.get_crypto_manager(cert_path, cert_password)
        problem = crypto_mgr.certificate_problem(eic_popl, environment)
        if problem:
            logger.error(f"EET not sent for receipt {receipt_number}: {problem}")
            return {
                "pok": None,
                "fik": None,
                "bkp": None,
                "pkp": None,
                "eet_status": "OFFLINE_PENDING",
                "is_sent_to_eet": False,
                "error": f"CERT: {problem}",
            }
        # Audit M1: a message the EET schema refuses is never sent. It is terminal: resends
        # repeat the stored identity and receipt number, so no retry can fix it.
        problem = (eet_identity_problem(eic_popl, id_jednotky, id_pokl)
                   or porad_cis_problem(receipt_number)
                   or (None if abs(total_amount) < MAX_EET_AMOUNT
                       else "Celková tržba musí být menší než 100 000 000 Kč."))
        if problem:
            logger.error(f"EET not sent for receipt {receipt_number}: {problem}")
            return {
                "pok": None,
                "fik": None,
                "bkp": None,
                "pkp": None,
                "eet_status": "ERROR",
                "is_sent_to_eet": False,
                "error": f"VALIDATION: {problem}",
            }
        if total_amount == 0:
            total_amount = 0.0  # a -0.0 would be sent as "-0.00"
        pkp, bkp = crypto_mgr.compute_pkp_and_bkp(
            eic_popl=eic_popl,
            id_jednotky=id_jednotky,
            id_pokl=id_pokl,
            porad_cis=receipt_number,
            dat_trzby=dat_trzby,
            celk_trzba=total_amount
        )

        # 2. Submit WS-Security Signed SOAP XML message
        eet_res = soap_client.send_sale_to_eet(
            eic_popl=eic_popl,
            id_jednotky=id_jednotky,
            id_pokl=id_pokl,
            porad_cis=receipt_number,
            dat_trzby=dat_trzby,
            celk_trzba=total_amount,
            pkp=pkp,
            bkp=bkp,
            prvni_zaslani=prvni_zaslani,
            overeni=False,
            private_key=crypto_mgr.private_key,
            certificate=crypto_mgr.certificate
        )

        return {
            "pok": eet_res.get("pok"),
            "fik": eet_res.get("fik"),
            "bkp": bkp,
            "pkp": pkp,
            "eet_status": eet_res.get("status", "EVD_OK"),
            "is_sent_to_eet": eet_res.get("status") == "EVD_OK",
            "error": eet_res.get("error"),
            "warnings": eet_res.get("warnings") or [],
        }

    def verify_eet_connection(self, store_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Sends verification message (overeni = true) to test server connectivity & certificate.
        """
        eic_popl = store_config.get("eic_popl") or store_config.get("dic") or ""
        id_jednotky = str(store_config.get("id_jednotky") or store_config.get("id_provozovny") or "")
        id_pokl = str(store_config.get("id_pokl") or "")
        cert_path = store_config.get("eet_cert_path") or ""
        cert_password = store_config.get("eet_cert_password") or ""
        environment = store_config.get("eet_environment") or "playground"

        dat_trzby = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        crypto_mgr = self.get_crypto_manager(cert_path, cert_password)
        cert_info = crypto_mgr.get_certificate_info()
        if environment not in EET_ENVIRONMENTS:
            return {
                "status": "ERROR",
                "environment": environment,
                "pok": None,
                "fik": None,
                "bkp": None,
                "certificate_info": cert_info,
                "detail": f"CONFIG: unknown EET environment {environment!r}",
            }
        problem = eet_identity_problem(eic_popl, id_jednotky, id_pokl)
        if problem:
            return {
                "status": "ERROR",
                "environment": environment,
                "pok": None,
                "fik": None,
                "bkp": None,
                "certificate_info": cert_info,
                "detail": f"VALIDATION: {problem}",
            }
        problem = crypto_mgr.certificate_problem(eic_popl, environment)
        if problem:
            return {
                "status": "ERROR",
                "environment": environment,
                "pok": None,
                "fik": None,
                "bkp": None,
                "certificate_info": cert_info,
                "detail": f"CERT: {problem}",
            }
        pkp, bkp = crypto_mgr.compute_pkp_and_bkp(
            eic_popl=eic_popl,
            id_jednotky=id_jednotky,
            id_pokl=id_pokl,
            porad_cis="VERIFY-0001",
            dat_trzby=dat_trzby,
            celk_trzba=1.00
        )

        soap_client = EETSoapClient(environment=environment)
        eet_res = soap_client.send_sale_to_eet(
            eic_popl=eic_popl,
            id_jednotky=id_jednotky,
            id_pokl=id_pokl,
            porad_cis="VERIFY-0001",
            dat_trzby=dat_trzby,
            celk_trzba=1.00,
            pkp=pkp,
            bkp=bkp,
            prvni_zaslani=True,
            overeni=True,
            private_key=crypto_mgr.private_key,
            certificate=crypto_mgr.certificate
        )

        return {
            "status": "SUCCESS" if eet_res.get("status") in ["VERIFIED", "EVD_OK"] else "ERROR",
            "environment": environment,
            "pok": eet_res.get("pok"),
            "fik": eet_res.get("fik"),
            "bkp": bkp,
            "certificate_info": cert_info,
            "detail": eet_res.get("error") or "Testovací ověřovací zpráva byla úspěšně zpracována."
        }
