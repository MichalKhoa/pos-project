"""Client for the CA EET REST API that renews the cash register certificate (caeetapi_jwt.yml).

Every call is authorised by a short-lived RS256 JWT signed with the certificate being renewed.
Only the production CA is used: the playground certificates are static test files that this API
does not renew (docs/plans/EET_CERT_RENEWAL_PLAN.md, fact 13).

Secrets (token, PKCS#12 bytes, password) are never logged and never put in an exception message.
"""
import base64
import hashlib
import json
import time
import uuid
from typing import Any, Dict, List, Optional

import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

CA_EET_PRODUCTION_URL = "https://ca.caeet.gov.cz/api"
JWT_LIFETIME_SECONDS = 120  # the CA refuses exp - iat > 300 s
REQUEST_TIMEOUT_SECONDS = 15

# CAEETError.kind
TRANSIENT = "transient"        # network, 429, 5xx: retry later
UNAUTHORIZED = "unauthorized"  # 401: certificate unknown, revoked or expired
INVALID = "invalid"            # 400 or an answer that does not match the spec
NOT_FOUND = "not_found"        # 404
CONFLICT = "conflict"          # 409: request is not in a state this call allows

_STATUS_KINDS = {401: UNAUTHORIZED, 404: NOT_FOUND, 409: CONFLICT, 429: TRANSIENT}


class CAEETError(Exception):
    def __init__(self, kind: str, message: str, http_status: Optional[int] = None):
        super().__init__(message)
        self.kind = kind
        self.http_status = http_status


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def build_jwt(certificate: x509.Certificate, private_key: rsa.RSAPrivateKey,
              now: Optional[float] = None, lifetime: int = JWT_LIFETIME_SECONDS) -> str:
    """Compact JWS: header {alg RS256, typ JWT, x5t#S256}, payload {iat, exp}."""
    iat = int(time.time() if now is None else now)
    x5t = _b64url(hashlib.sha256(certificate.public_bytes(serialization.Encoding.DER)).digest())
    header = {"alg": "RS256", "typ": "JWT", "x5t#S256": x5t}
    payload = {"iat": iat, "exp": iat + lifetime}
    signing_input = ".".join(
        _b64url(json.dumps(part, separators=(",", ":")).encode("utf-8")) for part in (header, payload)
    )
    signature = private_key.sign(signing_input.encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return f"{signing_input}.{_b64url(signature)}"


class CAEETClient:
    """Calls the CA EET API with the certificate held by `crypto_manager` (an EETCryptoManager)."""

    def __init__(self, crypto_manager, environment: str, timeout: float = REQUEST_TIMEOUT_SECONDS):
        if environment != "production":
            raise CAEETError(INVALID, f"no CA EET renewal API for environment {environment!r}")
        if crypto_manager.certificate is None or not isinstance(crypto_manager.private_key, rsa.RSAPrivateKey):
            raise CAEETError(UNAUTHORIZED, "no RSA certificate loaded to sign the CA request")
        self._crypto = crypto_manager
        self._base_url = CA_EET_PRODUCTION_URL
        self._timeout = timeout

    def _call(self, method: str, path: str) -> requests.Response:
        token = build_jwt(self._crypto.certificate, self._crypto.private_key)
        try:
            response = requests.request(
                method, self._base_url + path, timeout=self._timeout, allow_redirects=False,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
        except requests.RequestException as e:
            raise CAEETError(TRANSIENT, f"CA EET not reachable: {type(e).__name__}") from None
        if response.status_code >= 400:
            # only 429 and 5xx can pass by themselves; any other unexpected status is a hard error
            kind = _STATUS_KINDS.get(response.status_code, TRANSIENT if response.status_code >= 500 else INVALID)
            raise CAEETError(kind, f"CA EET {method} {path.rsplit('/', 1)[-1]}: {self._error_text(response)}",
                             response.status_code)
        return response

    @staticmethod
    def _error_text(response: requests.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            body = None
        message = body.get("message", "") if isinstance(body, dict) else ""
        return f"HTTP {response.status_code} {message}".strip()

    @staticmethod
    def _json(response: requests.Response) -> Dict[str, Any]:
        try:
            body = response.json()
        except ValueError:
            raise CAEETError(INVALID, "CA EET answered with something that is not JSON") from None
        if not isinstance(body, dict):
            raise CAEETError(INVALID, "CA EET answered with an unexpected JSON shape")
        return body

    @staticmethod
    def _req_id(value: Any) -> str:
        try:
            return str(uuid.UUID(str(value)))
        except ValueError:
            raise CAEETError(INVALID, "CA EET request id is not a UUID") from None

    def request_renew(self) -> str:
        """POST /request/renew. Returns the new request id."""
        body = self._json(self._call("POST", "/request/renew"))
        return self._req_id(body.get("reqId"))

    def status(self, req_id: str) -> Dict[str, Any]:
        """GET /request/{id}/status: {state, pollAfterSeconds?, rejectedReason?}.

        state is INPROCESS, ISSUED, DELIVERING, FINISHED or REJECTED.
        """
        body = self._json(self._call("GET", f"/request/{self._req_id(req_id)}/status"))
        if body.get("state") not in ("INPROCESS", "ISSUED", "DELIVERING", "FINISHED", "REJECTED"):
            raise CAEETError(INVALID, "CA EET answered with an unknown request state")
        return body

    def claim(self, req_id: str) -> Dict[str, Any]:
        """POST /request/{id}/claim-download: {pkcs12: bytes, password: str, certificate: dict}.

        Allowed in state ISSUED and DELIVERING, so it can be repeated until `ack`.
        """
        body = self._json(self._call("POST", f"/request/{self._req_id(req_id)}/claim-download"))
        try:
            pkcs12_bytes = base64.b64decode(body["pkcs12"], validate=True)
            password = body["password"]
            certificate = body["certificate"]
        except (KeyError, TypeError, ValueError):
            raise CAEETError(INVALID, "CA EET claim-download answer is incomplete") from None
        if not pkcs12_bytes or not isinstance(password, str) or not isinstance(certificate, dict):
            raise CAEETError(INVALID, "CA EET claim-download answer is incomplete")
        return {"pkcs12": pkcs12_bytes, "password": password, "certificate": certificate}

    def ack(self, req_id: str) -> None:
        """POST /request/{id}/ack-download. Only after the new file is installed: the CA then drops it."""
        self._call("POST", f"/request/{self._req_id(req_id)}/ack-download")

    def not_finished(self) -> List[str]:
        """GET /request/not-finished: ids of open requests (INPROCESS, ISSUED, DELIVERING)."""
        body = self._json(self._call("GET", "/request/not-finished"))
        data = body.get("data")
        if not isinstance(data, list):
            raise CAEETError(INVALID, "CA EET not-finished answer has no data list")
        return [self._req_id(item) for item in data]
