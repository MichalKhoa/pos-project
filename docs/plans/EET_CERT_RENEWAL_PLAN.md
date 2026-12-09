# EET Certificate Auto-Renewal: Implementation Plan

Status: APPROVED 2026-12-09 with the default decisions in section 3, except decision 6 (owner: playground cannot be renewed, the real test happens later in production). Phase 1 implemented and committed 2026-12-09. Phase 2 implemented 2026-12-09, not yet committed. One change to decision 4: a fifth column, `eet_renew_retry_after`, holds the back-off, so `eet_renew_last_attempt_at` is for display only.
Spec: [`docs/eet_docs/caeetapi_jwt.yml`](../eet_docs/caeetapi_jwt.yml), [`CAEET_postupy_zadost_certifikat_v2.md`](../eet_docs/markdown/CAEET_postupy_zadost_certifikat_v2.md), [`CAEET_certifikacni_politika_v1.md`](../eet_docs/markdown/CAEET_certifikacni_politika_v1.md).
Follows [`EET_REMAINING_PLAN.md`](EET_REMAINING_PLAN.md) (certificate cache by file stat, `install_certificate`).

## 1. Goal

The POS renews its own EET `.p12` before it expires. The cashier and the technician do nothing. A failed renewal never touches the active certificate, and the app tells the technician when it keeps failing.

Done means these repros pass as tests (CA API mocked with `requests` stubs):

| Repro | Today | Target |
| --- | --- | --- |
| Certificate has 20 days left, EET on | nothing happens | daemon requests renewal, installs the new `.p12`, config points to it, next sale is signed with it |
| Certificate has 60 days left | nothing | nothing is requested |
| CA answers `INPROCESS` then `ISSUED` | n/a | client waits `pollAfterSeconds`, then claims |
| Process stops after `/request/renew` and before the claim | n/a | next cycle finds the request with `/request/not-finished` and resumes it. No second request is created |
| Downloaded file fails to load, has a wrong DIC, or is a playground certificate in production | n/a | not installed, not acknowledged, old certificate unchanged, error stored |
| Install succeeds | n/a | `ack-download` is sent only after the file is on disk and the config is committed |
| `ack-download` fails | n/a | renewal still counts as done, the next cycle sees `FINISHED` or retries the ack only |
| CA answers 429, 5xx, timeout | n/a | no change, retry after a back-off, daemon thread never blocks sales |
| CA answers `REJECTED` or 401 | n/a | error stored with the reason, retry once a day, warning stays visible |
| Certificate already expired | n/a | no request (CA refuses it); status shows "renew manually in the EET portal" |
| `eet_auto_renew` off | n/a | nothing is requested |
| Environment is `playground` | n/a | nothing is requested; status says renewal does not apply (fact 13) |

## 2. Facts that shape the plan

1. **The API is three calls.** `POST /request/renew` returns `reqId`. `GET /request/{reqId}/status` returns `INPROCESS | ISSUED | DELIVERING | FINISHED | REJECTED`. `POST /request/{reqId}/claim-download` returns `{pkcs12 (base64), password (8 chars), certificate{sn, validFrom, validTo}}`. `POST /request/{reqId}/ack-download` (204) closes it. `GET /request/not-finished` lists open `reqId`s for the DIC of the signing certificate.
2. **Auth is a self-signed JWT.** `alg: RS256`, `x5t#S256` = base64url(SHA-256(DER cert)), payload with `iat` and `exp`; `exp - iat` at most 300 s. Signed with the private key of the certificate being renewed, which must still be valid. No `x5c`.
3. **The CA generates the new key pair.** The new `.p12` and its password come from the CA in `claim-download`. We store the password the same way as today (`set_encrypted_cert_password`).
4. **Claim is repeatable until ack.** State `DELIVERING` allows a second claim, so a crash between claim and install loses nothing for 30 days. Ack is the point of no return, so it comes last.
5. **A renewal can be rediscovered without our own state.** `not-finished` returns open requests, so the daemon needs no table to resume. It does need a place to show the last result, see decision 4.
6. **Policy:** renew 2 to 3 weeks before expiry; certificates last 366 days; an expired or revoked certificate cannot be renewed (manual issue in the EET portal).
7. **The unused `CA_EET_URLS` dict in `eet_service.py` was removed** in Phase 1. `eet_ca_client.py` holds the one URL it needs, `https://ca.caeet.gov.cz/api` (production). The POS only has the environments `playground` and `production`, and the client stays free of the xmlsec import that `eet_service` pulls in.
8. **Everything needed is already installed.** `requests` for HTTP, `cryptography` for RS256 signing (`private_key.sign(..., PKCS1v15(), SHA256())`) and for `pkcs12`. No PyJWT: a compact JWS is about 10 lines.
9. **Install path exists.** `install_certificate` (`eet_service.py:32`) loads the file before it replaces anything. The renewal adds the same checks the upload gets (`certificate_problem` against the stored DIC and environment).
10. **The new certificate takes effect at once.** The cache key includes the file's stat and the config path is read per batch (`get_crypto_manager`). A batch already running keeps the old, still valid certificate.
11. **Daemon loop is every 60 s** (`run_eet_resend_loop`). A renewal check is two cheap comparisons per cycle, with a once-per-attempt back-off, so it can live there, but it must not hold `_send_lock` while it waits on the CA.
12. **New columns migrate by themselves.** `database.py:93` adds missing columns with `ALTER TABLE ... ADD COLUMN`.
13. **The playground certificate cannot be renewed through the CA API.** The three playground `.p12` files are shared test certificates issued by a separate "EET CA 2 PLAYGROUND" (`ca_eet-root_cert-playground.crt`), published as a static zip (`EET_pristupove_provozni_informace_playground_1_1.pdf`, section 3.1). The CA API hosts in the spec are the test, zkus and production CA sites, none of them is the playground CA. So renewal runs in `production` only.

## 3. Decisions (defaults proposed, tell me if you want another)

1. **Start renewing at 21 days before expiry.** Matches the CA recommendation (2 to 3 weeks) and leaves 3 weeks of daily retries.
2. **On by default, with a switch.** `eet_auto_renew` (default true) in the store config; a technician can turn it off. Safe because a failed renewal changes nothing.
3. **Keep the old `.p12` file.** The new file is written as `eet_<serial>.p12` next to it; the config points to the new one. No deletion, so a rollback is one path edit. Old files stay (they expire by themselves).
4. **Store the last result in 4 nullable `StoreConfigModel` columns:** `eet_renew_last_attempt_at`, `eet_renew_last_error`, `eet_renew_req_id`, `eet_renewed_at`. Shown in `/eet/status` and the Technician tab. The rest is derived from the CA.
5. **Back-off:** one attempt per hour on a transient error, one per day after a `REJECTED` or 401.
6. **No live test for now.** Playground certificates cannot be renewed (fact 13), so the feature is built and tested against a mocked CA only. The live test happens later, with a production certificate, through the manual button (`POST /eet/renew-cert`).

## 4. Phases

### Phase 1: CA client and JWT (backend only, no behaviour change)

- New `backend/services/eet_ca_client.py`:
  - `build_jwt(cert, private_key, now)` returns the compact RS256 token (`x5t#S256`, `iat`, `exp = iat + 120`).
  - `CAEETClient(environment, crypto_manager)` with `request_renew()`, `status(req_id)`, `claim(req_id)`, `ack(req_id)`, `not_finished()`. Timeouts 15 s. Maps HTTP errors and error DTOs to one `CAEETError(kind, message)` with `kind` in `transient | rejected | unauthorized | conflict`.
  - Never logs the token, the `.p12` bytes or the password.
- Tests `backend/tests/test_eet_ca_client.py`: JWT header and claims and signature verify against the certificate's public key; each status and error maps to the right kind; secrets absent from log output.
- Check: `python -m unittest backend.tests.test_eet_ca_client`.
- Next-phase model: Sonnet, medium effort. `/code-review` high (signing code).

### Phase 2: Renewal flow and install (backend)

- New `backend/services/eet_renewal.py` with `renew_certificate_if_due(db, now)` and `renew_certificate_now(db)`:
  1. Return when EET is off, the environment is not `production`, auto-renew is off, no certificate loaded, certificate expired, or more than 21 days remain (the "now" variant skips the days check).
  2. Respect the back-off from decision 5.
  3. `not_finished()`; resume the first open request, else `request_renew()`.
  4. Poll `status` with `pollAfterSeconds`, at most 60 s per call. Past that, store the req id and return; the next cycle resumes.
  5. On `ISSUED` or `DELIVERING`: `claim()`, decode base64, then validate with `EETCryptoManager` on a temp file: loads, `certificate_problem(dic, environment)` is None, `not_valid_after` later than the current one.
  6. Write `eet_<sn>.p12` with `os.replace`, set `eet_cert_path`, `set_encrypted_cert_password`, `eet_renewed_at`, commit. Then `ack()`. If ack fails, log and keep going.
  7. On any failure store `eet_renew_last_error` and leave the config untouched.
- Hook into `run_eet_resend_loop` as a separate try block after `resend_pending_offline_sales()`; it does not take `_send_lock`.
- New columns (decision 4) and `eet_auto_renew` in `models.py`; `/eet/status` returns them.
- `POST /api/v1/eet/renew-cert` runs `renew_certificate_now` (technician button).
- Tests `backend/tests/test_eet_renewal.py` cover every row in section 1, using a generated test CA-signed `.p12` fixture and a fake client.
- Check: backend suite (300 tests plus new ones) green.
- Next-phase model: Opus, high effort. `/code-review` high (touches `eet*`, config migration).

### Phase 3: Technician tab and warnings (frontend)

- `TechnicianTab.jsx`: auto-renew switch, last result line (renewed at, last error), "Renew now" button; text in CZ, VI and EN in `translations.js`.
- `useOfflineSync` / banner: show a warning when the certificate has fewer than 14 days left and renewal keeps failing, using the existing `EetDeadlineBanner` pattern.
- Tests in Vitest for the switch, the button and the banner.
- Check: `npm run test`, `npm run lint`, `npm run build`.
- Next-phase model: Sonnet, medium effort. `/code-review` medium.

### Phase 4: Docs and memory

- `docs/ARCHITECTURE.md` (new service, new columns, new endpoint), `backend/README.md`, `.serena/memories/backend/eet.md`, one projectmem decision per section 3 item that changed.
- Instruction and doc edits only; no code review needed.

## 5. Out of scope

- Deleting old certificate files.
- First-time certificate issue (needs the portal login, cannot be automated).
- Renewing an expired or revoked certificate (the CA refuses it).
- Several certificates or several stores per install.

## 6. Risks

- **No real CA in tests.** The mocked flow can match the spec and still differ from the live CA (field names, header case). Mitigation: the first live run uses the manual button with a production certificate that still has months left, so a failure changes nothing. Until then the feature is untested against the real CA.
- **Clock skew breaks the JWT** (`iat`/`exp`). A POS with a wrong clock would also break EET `dat_trzby`; the error text names the clock.
- **Two sales batches race the swap.** Safe by fact 10: the old certificate stays valid until its expiry.
