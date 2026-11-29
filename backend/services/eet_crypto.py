import base64
import hashlib
import logging
from datetime import datetime, timezone
from typing import Tuple, Optional
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

logger = logging.getLogger("pos-eet-crypto")


class EETCryptoManager:
    """
    EET 2.0 (v4.1) Cryptographic Manager.
    Loads PKCS#12 (.p12) certificate files and computes:
    1. PKP (Podpisový Kód Poplatníka) - RSA-SHA256 signature
    2. BKP (Bezpečnostní Kód Poplatníka) - SHA-1 formatted security hash
    """

    def __init__(self, p12_path: str = "", password: str = ""):
        self.p12_path = p12_path
        self.password = password
        self.private_key = None
        self.certificate = None
        self.additional_certs = []
        self.load_error: Optional[str] = None

        if p12_path:
            self.load_p12_certificate(p12_path, password)

    def load_p12_certificate(self, p12_path: str, password: str) -> bool:
        """Loads and parses a PKCS#12 (.p12) certificate file."""
        try:
            with open(p12_path, "rb") as f:
                p12_data = f.read()

            pwd_bytes = password.encode("utf-8") if password else None
            private_key, cert, additional_certs = pkcs12.load_key_and_certificates(
                p12_data, pwd_bytes
            )

            self.private_key = private_key
            self.certificate = cert
            self.additional_certs = additional_certs or []
            self.p12_path = p12_path
            self.password = password

            if cert.not_valid_after_utc < datetime.now(timezone.utc):
                raise ValueError(
                    f"EET certificate expired on {cert.not_valid_after_utc.isoformat()}. "
                    "Renew the PKCS#12 certificate before sending fiscal data."
                )

            logger.info(f"Successfully loaded EET .p12 certificate from {p12_path}")
            self.load_error = None
            return True
        except Exception as e:
            logger.error(f"Failed to load EET .p12 certificate ({p12_path}): {e}")
            self.private_key = None
            self.certificate = None
            self.load_error = str(e) or type(e).__name__
            return False

    def certificate_problem(self, eic_popl: str, environment: str) -> Optional[str]:
        """
        Returns why this certificate must not sign EET data, or None when it may (audit C2).
        Checked before every send, so a cached certificate that expires later is caught too.
        """
        if self.private_key is None or self.certificate is None:
            return f"no valid certificate loaded ({self.load_error or 'no certificate configured'})"
        if not isinstance(self.private_key, rsa.RSAPrivateKey):
            return "certificate key is not RSA (EET requires RSA-SHA256)"
        now = datetime.now(timezone.utc)
        if self.certificate.not_valid_after_utc < now:
            return f"certificate expired on {self.certificate.not_valid_after_utc.isoformat()}"
        if self.certificate.not_valid_before_utc > now:
            return f"certificate not valid before {self.certificate.not_valid_before_utc.isoformat()}"
        cns = [a.value for a in self.certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
        if (eic_popl or "").strip().upper() not in [str(cn).strip().upper() for cn in cns]:
            return f"certificate subject {', '.join(map(str, cns)) or '(no CN)'} does not match DIC {eic_popl}"
        if environment == "production" and "playground" in self.certificate.issuer.rfc4514_string().lower():
            return "playground certificate cannot be used in production"
        return None

    def build_plaintext_seed(
        self,
        eic_popl: str,
        id_jednotky: str,
        id_pokl: str,
        porad_cis: str,
        dat_trzby: str,
        celk_trzba: float
    ) -> str:
        """
        Builds the standardized EET v4.1 canonical seed string:
        {eic_popl}|{id_jednotky}|{id_pokl}|{porad_cis}|{dat_trzby}|{celk_trzba}
        """
        from services.security_utils import round_currency
        formatted_amount = f"{round_currency(celk_trzba):.2f}"
        return f"{eic_popl}|{id_jednotky}|{id_pokl}|{porad_cis}|{dat_trzby}|{formatted_amount}"

    def compute_pkp_and_bkp(
        self,
        eic_popl: str,
        id_jednotky: str,
        id_pokl: str,
        porad_cis: str,
        dat_trzby: str,
        celk_trzba: float
    ) -> Tuple[str, str]:
        """
        Computes PKP (Base64 RSA-SHA256 signature) and BKP (5x8 hex hash).
        """
        seed = self.build_plaintext_seed(
            eic_popl, id_jednotky, id_pokl, porad_cis, dat_trzby, celk_trzba
        )
        seed_bytes = seed.encode("utf-8")

        if self.private_key is None:
            # Audit C2: no simulated codes. A receipt must never carry a PKP/BKP that EET cannot verify.
            raise RuntimeError("No EET private key loaded; cannot compute PKP/BKP")

        raw_signature = self.private_key.sign(seed_bytes, padding.PKCS1v15(), hashes.SHA256())
        pkp_b64 = base64.b64encode(raw_signature).decode("utf-8")
        # BKP is SHA-1 hash of the raw RSA signature
        sha1_digest = hashlib.sha1(raw_signature).hexdigest().upper()
        bkp_formatted = "-".join([sha1_digest[i:i+8] for i in range(0, 40, 8)])
        return pkp_b64, bkp_formatted

    def get_certificate_info(self) -> dict:
        """Returns metadata about the loaded certificate."""
        if not self.certificate:
            return {
                "loaded": False,
                "subject": None,
                "issuer": None,
                "serial_number": None,
                "not_valid_after": None
            }

        return {
            "loaded": True,
            "subject": self.certificate.subject.rfc4514_string(),
            "issuer": self.certificate.issuer.rfc4514_string(),
            "serial_number": str(self.certificate.serial_number),
            "not_valid_after": self.certificate.not_valid_after_utc.isoformat()
        }
