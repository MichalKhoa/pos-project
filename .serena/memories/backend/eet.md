# EET 2.0 Fiscalization Engine

Czech Republic EET 2.0 fiscal signing and SOAP communication services in `/backend/services`.

## Components
- [eet_crypto.py](file:///c:/Users/micha/Documents/GitHub/pos-project-himmel/backend/services/eet_crypto.py): 
  - PKCS#12 (`.p12`) certificate parsing via `cryptography`.
  - RSA-SHA256 PKP (Podpisový Kód Poplatníka) signature generation.
  - SHA-1 BKP (Bezpečnostní Kód Poplatníka) formatted hex code generation.
- [eet_soap.py](file:///c:/Users/micha/Documents/GitHub/pos-project-himmel/backend/services/eet_soap.py): 
  - WS-Security 1.0 SOAP envelope builder (v4.1).
  - Dispatcher to Finanční správa ČR (Playground: `https://pg.trzbyeet.gov.cz/eet/services/EETServiceSOAP/v4`, Production: `https://trzbyeet.gov.cz/eet/services/EETServiceSOAP/v4`).
  - Handles FIK (Fiskální Identifikační Kód) responses and fault handling.
- [eet_service.py](file:///c:/Users/micha/Documents/GitHub/pos-project-himmel/backend/services/eet_service.py): High-level orchestrator; stores transaction status (`EVD_OK`, `OFFLINE_PENDING`, `REJECTED`).
- [eet_ca_client.py](file:///c:/Users/micha/Documents/GitHub/pos-project-himmel/backend/services/eet_ca_client.py): CA EET REST client (RS256 JWT, renew/status/claim/ack/not-finished). Production CA only: playground certificates are static test files and cannot be renewed. Plan: `docs/plans/EET_CERT_RENEWAL_PLAN.md`.
- [eet_renewal.py](file:///c:/Users/micha/Documents/GitHub/pos-project-himmel/backend/services/eet_renewal.py): auto-renewal flow. `renew_certificate_if_due` (daemon, every 60 s cycle, outside `_send_lock`) and `renew_certificate_now` (`POST /api/v1/eet/renew-cert`). Starts 21 days before expiry, production only. Resumes an open CA request (`eet_renew_req_id`, also set after install until ack succeeds). Validates the download on a temp file (loads, DIC, not playground, lasts longer), writes `eet_<serial>.p12` with mode 600, commits the config, then acks. Back-off in `eet_renew_retry_after`: 1 h transient, 1 day for 401, rejected, bad answer or bad file. `renewal_status` feeds `/eet/status`. Switch: `eet_auto_renew` / `eetAutoRenew` in `/config`. An expired certificate does not load, so it shows as `no_certificate`.
- [caeetapi_jwt.yml](file:///c:/Users/micha/Documents/GitHub/pos-project-himmel/docs/eet_docs/caeetapi_jwt.yml): 
  - OpenAPI 3.1 spec for CA EET automated certificate renewal via RS256 JWT tokens.
  - Official Server URLs (updated 30.09.2026):
    - Test: `https://ca.test.caeet.gov.cz/api`
    - Zkušební: `https://ca.zkus.caeet.gov.cz/api`
    - Production: `https://ca.caeet.gov.cz/api`
- **CA EET Trust Anchors (`backend/certs/` & `docs/eet_docs/`)**:
  - `ca_eet-root_test.pem` & `ca_eet-sub_test.pem` (Test CA, exp. 2036 / 2030)
  - `ca_eet-root_zkus.pem` & `ca_eet-sub_zkus.pem` (Zkušební / neprodukční CA, exp. 2036 / 2030)
  - `ca_eet-root_prod.pem` & `ca_eet-sub_prod.pem` (Produkční CA, exp. 2036 / 2030)
- [eet_resend_daemon.py](file:///c:/Users/micha/Documents/GitHub/pos-project-himmel/backend/services/eet_resend_daemon.py): 
  - Background daemon thread running every 60 seconds auto-flushing offline pending sales.
  - Generates audit trails in `eet_audit_logs`.

## Hardening & Security Features
- **Fernet AES-256 Password Encryption**: Certificate passwords encrypted at rest using machine key stored in `backend/.secret_key` with `0o600` restricted permissions.
- **Audit Logging API**: Endpoints `/api/v1/eet/audit-logs`, `/api/v1/eet/offline-queue`, `/api/v1/eet/force-resend`.
- **Receipt Legal Formatting**:
  - Online sales print `FIK` + `BKP`.
  - Offline pending sales print `PKP` + `BKP` + notice `Vystaveno ve zjednodušeném (neonline) režimu EET`.

## Related Memories
- Sales database storage: `mem:database`
