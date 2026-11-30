# EET backend audit (2026-11-29)

Scope: `backend/services/eet_service.py`, `eet_soap.py`, `eet_crypto.py`, `eet_resend_daemon.py`, `backend/routers/eet.py`, and the EET part of `backend/routers/sales.py` (`create_sale`).
Reference: the KasaDoKapsy implementation (`lib/core/eet/*`, `background_eet_worker.dart`) and the official EET 2.0 material in `KasaDoKapsy/docs/eet_reference/` (XSD v4.1, interface description v1.2, developer seminar of 23 June 2026).

Status (2026-11-30): C1, C2, C3, H1 and H4 are fixed by [`docs/plans/EET_SAFETY_PLAN.md`](../plans/EET_SAFETY_PLAN.md) (commits 7bb0713, b4990cc, ed7a29b and the Phase 4 clean-up). H2 and H3 (commit 6796979), H5 and H6 (b010231), M1 and M7 (a1f7d66), M3 and M5 (Phase 4) and M4 (Phase 5) are fixed by [`docs/plans/EET_REMAINING_PLAN.md`](../plans/EET_REMAINING_PLAN.md). M2 is mostly fixed (a naive non-UTC client timestamp remains) and M6 is tracked as audit C1 (Batch G). Line numbers below describe the code as audited.

## What works

- The WS-Security signature is correct. A local check signed a message with the official playground certificate (`CA_EET-Playground-CZ00000019.p12`). xmlsec verified the signature, and the `<Trzba>` body validated against `EETXMLSchema.xsd`.
- The endpoint URLs, the `SOAPAction` value, the namespaces, the exclusive C14N and the RSA-SHA256/SHA-256 algorithms match the official sample request.
- The 3 s timeout meets the 2 s minimum response limit.
- The resend daemon stops after 3 consecutive failures, skips work when EET is off, and writes an audit row for each attempt.
- An expired certificate is detected when it loads. The upload size is limited and the filename is reduced to its basename.

## Findings

### Critical

**C1. A made-up POK is stored and printed as a real FIK.**
*Status: Fixed in Phase 1; the Phase 4 migration `clear_fabricated_fik` removes FIKs stored by older builds.*
When the server is unreachable in offline mode, `send_sale_to_eet` returns `pok = f"{uuid4()}-ff"` (`eet_soap.py:296-306`). The `overeni_ok` branch does the same (`eet_soap.py:269-277`). `create_sale` stores this value in `fik_code`. The printer then prints `FIK: …` under the heading "Běžný online režim", because it only checks that `fik` is set (`escpos_service.py:1162-1173`). The fake value matches the official `PokType` pattern and ends in `-ff`, the playground marker. So the customer gets a receipt that claims a registration that never happened.
KasaDoKapsy keeps `fik = null` until a real `<Potvrzeni pok>` arrives. It also treats an EVD_OK without a POK as still pending (R3-02).
Fix: never generate a POK. On failure, store `fik_code = NULL` and `eet_status = OFFLINE_PENDING`.

**C2. A missing or bad certificate leads to fake codes and unsigned messages.**
*Status: Fixed in Phase 1: `certificate_problem` refuses to sign or send in every environment.*
`load_p12_certificate` catches all errors (wrong password, expired, corrupt file) and leaves `private_key = None` (`eet_crypto.py:56-60`). After that:
- `compute_pkp_and_bkp` returns a fake SHA-256 "PKP" and a SHA-1 "BKP" of the plain seed (`eet_crypto.py:112-118`), and the receipt prints them.
- `_build_lxml_envelope` sends the message with no `wsse:Security` header (`eet_soap.py:74-79`), also in production.

There is no check that the certificate subject matches `eic_popl`, no check that a playground certificate is not used in production, and no "not yet valid" check.
KasaDoKapsy refuses all five cases in production before it sends anything (`eet_soap_client.dart:414-473`). The sale stays queued with a certificate error.
Fix: in production, refuse to sign or send without a valid certificate whose DIC matches. Remove the simulation fallback from `compute_pkp_and_bkp`, or limit it to tests.

**C3. A resend is not the same message as the first attempt.**
*Status: Fixed in Phase 3: `eet_amount` and `eet_dat_trzby` rebuild the same body from the stored sale; `eet_retry_count` drives `prvni_zaslani`.*
The seminar rule: repeat the original body with a new header (new UUID, new `dat_odesl`, `prvni_zaslani` from true to false). `dat_trzby` and the amounts stay the same.
- `prvni_zaslani` is always `True` (`eet_service.py:81`), on resends too.
- `celk_trzba` changes between attempts. The first attempt uses the client `totalAmount`, which is the cash-rounded value (for example 4.00) (`sales.py:975-978`). The daemon and `/process-queue` use `sale.total_amount`, the exact value (3.50) (`eet_resend_daemon.py:56`, `eet.py:157`). The amount sent to the tax authority then differs from the receipt.
- `dat_trzby` is computed again from the stored timestamp on every attempt (see M2).

KasaDoKapsy stores `datTrzby` at the first attempt and reuses it (R2-10). It sets `prvni_zaslani = sendAttempts == 0` (R2-15).
Fix: store `dat_trzby`, `celk_trzba` and `send_attempts` on the sale at the first attempt and build every resend from them. Decide once which amount is `celk_trzba`. The amount received from the customer, including the cash rounding, is the usual choice.

### High

**H1. In online mode, an EET outage stops sales from being saved.**
*Status: Fixed in Phase 2: the SOAP client never raises, and `create_sale` always saves the sale.*
With `eet_mode = 0` (the default), a network failure raises `ConnectionError` (`eet_soap.py:292-294`). `create_sale` does not catch it (`sales.py:977-978`), so the API returns HTTP 500 and the sale is not written to SQLite. The server-side offline queue is never used for new sales. The sale survives only in the browser's localStorage queue, and every replay waits up to 3 s for EET again.
The law expects the opposite: issue the receipt, then send the data as soon as the connection is back, at most 48 h later.
Fix: always save the sale. On a connectivity failure, save it as `OFFLINE_PENDING` and let the daemon send it.

**H2. Permanent rejections are retried forever and block the queue.**
*Status: Fixed in Phase 1: a rejection is a terminal `ERROR` and leaves the queue.*
Every `<Chyba kod≠0>` becomes `status = ERROR` with `is_sent_to_eet = False`. The daemon query selects those rows again (`eet_resend_daemon.py:24-26`), oldest first, 20 at a time, and stops after 3 consecutive failures. So 3 permanently rejected old sales at the head of the queue stop every newer sale from being sent. Nothing tells apart `kod = -1` (temporary server error, retry) from `kod > 0` (rejection, do not retry).
KasaDoKapsy classifies failures as connectivity, certificate, validation or rejected (`EetFailureKind`). Rejections become a terminal `ERROR` and leave the queue.

**H3. Nothing stops two senders from submitting the same sale at the same time.**
*Status: Fixed in Phase 1: one lock around `resend_pending_offline_sales`.*
The daemon thread (every 60 s), `POST /process-queue` and `POST /force-resend` all read the same pending rows with no lock and no claim flag. One sale can be sent twice, both times with `prvni_zaslani = true`.
Fix: use one module-level lock around `resend_pending_offline_sales`. Make both endpoints call it.

**H4. `POST /process-queue` can lose confirmed POKs.**
*Status: Fixed in Phase 3: `/process-queue` calls `resend_pending_offline_sales()`.*
`eet.py:134-183` has no per-sale `try`. The first `ConnectionError` ends the request with HTTP 500 before `db.commit()`. Sales that EET already confirmed earlier in the same call lose their POK and get sent again. The endpoint also does not store `bkp`/`pkp`, writes no audit row, has no batch limit, and falls back to the test EIC `CZ00000019` when there is no config.
Fix: delete the loop and call `resend_pending_offline_sales()`, as `/force-resend` already does.

**H5. The certificate cache and the upload can keep an old certificate or delete the active one.**
*Status: Fixed in Phase 2: an upload is validated in a temp file first, and the cache key includes the file's mtime, inode and size.*
- `get_crypto_manager` caches managers by `"path:password"` and never clears the cache (`eet_service.py:28-33`). A renewed certificate uploaded with the same filename and the same password overwrites the file, but the old certificate stays in use until a restart. The status page also keeps showing the old expiry date. A failed load is cached too.
- `upload-cert` writes to `CERTS_DIR/<filename>` before it validates the file. If validation fails, it calls `os.remove`. When the upload has the same name as the active certificate, the active certificate is deleted while the config still points to it.

Fix: write to a temporary file, validate it, then move it into place. Clear the cache entry for that path after a successful upload.

**H6. The environment choice is not validated, and test responses are accepted in production.**
*Status: Fixed in Phase 2: only playground and production are accepted, and a test response in production is a terminal `ERROR`.*
Any value other than `"production"` selects the playground (`eet_soap.py:35`), and `upload-cert` accepts any string. A typo such as `"prod"` sends live sales to the playground. They get `EVD_OK` with `-ff` POKs that are not legally valid. Nothing checks the `test="true"` attribute or the `-ff` suffix.
Fix: accept only `playground` or `production`. When the environment is production, treat a response with `test="true"` or a `-ff` POK as an error.
KasaDoKapsy does not check the `test` flag either.

### Medium

**M1. No validation against the XSD before sending.**
*Status: Fixed in Phase 3: one validator for the settings save and the send (`store_identity.py`).*
The XSD requires: EIC `CZ\d{8,10}`, `id_jednotky` an integer from 1 to 999999999, `id_pokl` at most 20 characters, `porad_cis` at most 25 characters from `[0-9a-zA-Z.,:;/#-_ ]`, an amount below 100 000 000, and no `-0.00`. The builder accepts invalid values without complaint. The local check confirmed this: a body that fails the XSD was built with no error. `create_sale` also accepts a receipt number from the client if it is unique (`sales.py:915-917`). An invalid value leads to an EET rejection and then to the H2 loop.
KasaDoKapsy validates all of these before it sends (`isValidDic`, `isValidIdProvozovny`, `isValidIdPokladny`, `isValidPoradCis`, amount bounds).

**M2. `dat_trzby` formatting gives the right result only by coincidence.**
`ts_dt.strftime("%Y-%m-%dT%H:%M:%SZ")` adds `Z` without converting to UTC first (`eet_service.py:57`). `parse_iso_timestamp` marks naive values as Europe/Prague. Today the result is correct for two reasons: the client sends `toISOString()` (UTC), and SQLite stores UTC wall time that the daemon then labels Prague and prints with `Z`. A client that sends `+01:00` would shift `dat_trzby` by 1 to 2 hours.
Fix: call `.astimezone(timezone.utc)` before formatting, or store the string once (C3).

**M3. No monitoring of the 48 h deadline.**
*Status: Fixed in Phase 4: `/status` returns `deadline_level`, and a banner shows at 24 h and 44 h.*
The daemon retries silently. Nothing warns the cashier when the oldest unsent sale approaches 48 h.
KasaDoKapsy warns at 24 h and 44 h (`EetDeadlines`, `background_eet_worker.dart`).

**M4. Leftovers from EET 1.0.**
*Status: Fixed in Phase 5: the receipt prints "EET 2.0" with a FIK and "EET: čeká na odeslání" without one. PKP and BKP stay until the accountant confirms they can go. `eet_mode` is unused, the store dicts no longer carry it, and the column stays in the database.*
EET 2.0 drops BKP and the normal/simplified mode flag (seminar: "Vypuštění BKP, příznaku pro běžný/zjednodušený režim"). Yet `eet_mode = 1` ("simplified offline") still exists, and the receipt prints "Zjednodušený neonline režim" and PKP/BKP. These do not break the protocol, but they mislead the cashier and the customer.

**M5. Response handling.**
*Status: Fixed in Phase 4: lxml with entity expansion and network access off, and `Varovani` warnings stored in the audit row. The response signature is not verified (out of scope).*
- `xml.etree.ElementTree` parses data from the network. Use `defusedxml`, or lxml with `resolve_entities=False`.
- A SOAP `Fault` is not recognised.
- `Varovani` warnings are collected but never stored or shown.
- The response signature is not verified. KasaDoKapsy does not verify it either.

**M6. The EET endpoints have no authentication.**
`upload-cert` can replace the certificate and the environment. `force-resend` and `process-queue` can be triggered by anyone who can reach the API. This is already tracked as audit C1. It is listed here because it makes H3 and H6 reachable.

**M7. Fake defaults in the status and verify endpoints.**
*Status: Fixed in Phase 3.*
`/status` shows `CZ00000019` and `11` as if they were configured when the values are empty (`eet.py:50-55`). `/verify` with no DIC raises `ValueError`, which becomes HTTP 500.

## Comparison with KasaDoKapsy

| Safety | POS | KasaDoKapsy |
|---|---|---|
| Never fabricates a POK/FIK | yes (C1 fixed) | yes |
| Production refuses missing, foreign, playground, expired or not-yet-valid certificates | yes, in every environment (C2 fixed) | yes |
| Resend reuses `dat_trzby` and amount, `prvni_zaslani=false` | yes (C3 fixed) | yes |
| Sale saved even when EET is down | yes (H1 fixed) | yes |
| Terminal vs retryable failure classes | yes (H2 fixed) | yes |
| XSD pre-flight validation | yes, for the identity fields and the amount (M1 fixed) | yes |
| 48 h deadline reminders | yes, at 24 h and 44 h (M3 fixed) | yes |
| TLS failure explained as a clock problem | no | yes |
| `test="true"` / `-ff` check in production | no | no |
| Response signature verified | no | no |

## Suggested fix order

1. C1, C2, H1: these can print false fiscal data or lose sales.
2. C3, H2, H3, H4: queue correctness. They share one change: store the send state on the sale and route every resend through one locked function.
3. H5, H6, M1.
4. M2 to M7.
