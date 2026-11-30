# EET Safety: Implementation Plan (C1, C2, C3, H1)

Status: APPROVED 2026-11-29 with the default decisions in section 3. Phase 1 committed (7bb0713). Phase 2 committed (b4990cc). Phase 3 committed (ed7a29b). Phase 4 committed (dcd44f6). All phases done; PR #18. Remaining findings: [`EET_REMAINING_PLAN.md`](EET_REMAINING_PLAN.md).
Source: [`docs/audit/EET_AUDIT.md`](../audit/EET_AUDIT.md). projectmem issues #0016 (C1), #0017 (C2), #0018 (C3), #0019 (H1).
Reference implementation: KasaDoKapsy `lib/core/eet/eet_dispatcher.dart` and `eet_soap_client.dart`.

## 1. Goal

The POS never prints or stores fiscal data that EET did not issue. It never sends an unsigned or wrongly signed message. It always saves the sale. Every resend is the same message as the first attempt, with only a new header.

Done means these repros pass as tests:

| Repro | Today | Target |
| --- | --- | --- |
| EET unreachable, `eet_mode=1` | `fik_code = "<uuid>-ff"`, and the receipt prints the FIK | `fik_code = NULL`, `eet_status = OFFLINE_PENDING`, no FIK on the receipt |
| EET unreachable, `eet_mode=0` (default) | HTTP 500, and the sale is not saved | HTTP 201, the sale is saved as `OFFLINE_PENDING` |
| Certificate missing, expired or wrong password | an unsigned SOAP message is sent, and fake PKP/BKP are printed | nothing is sent, `OFFLINE_PENDING` with a certificate error, PKP/BKP `NULL` |
| Production, playground certificate | sent | not sent, certificate error |
| Certificate CN `CZ111…`, store DIC `CZ222…` | sent | not sent, certificate error |
| Cash sale 3.50 paid as 4, offline, then resent | first attempt `celk_trzba=4.00`, resend `3.50`, both with `prvni_zaslani=true` | both attempts `celk_trzba=4.00` with the same `dat_trzby`; the resend has `prvni_zaslani=false` |
| `/verify` with EET unreachable | `SUCCESS` (`VERIFIED_OFFLINE`) | `ERROR` with the network message |

## 2. Facts from the code that shape the plan

1. **`dat_trzby` can be computed again from the stored data.** The client sends `new Date().toISOString()` (`App.jsx:825`). `SaleModel.timestamp` therefore holds UTC wall time, naive in SQLite. One helper that turns a naive value into UTC and converts an aware value with `astimezone(UTC)` gives the same string on every attempt. No new column is needed.
2. **`celk_trzba` can be computed again from the stored data too:** `total_amount + cash_rounding`. Both columns already exist (Batch A). So the first attempt and every resend use one function, `eet_amount(sale)`.
3. **`eet_retry_count` already exists.** It becomes the attempt counter: increment it before each send, including the first one in `create_sale`. Then `prvni_zaslani = (count before this send == 0)`. No new column is needed.
4. **The offline fallback lives in `EETSoapClient.send_sale_to_eet`.** It fabricates the POK there (`eet_soap.py:270-277`, `296-306`), and in online mode it raises there (`292-294`). C1 and H1 are both fixed by one change in this function: return `OFFLINE_PENDING` with `pok = None` on every connectivity failure, and never raise. `offline_mode`/`eet_mode` no longer affects sending. The column stays; removing it is M4.
5. **The fake codes live in `EETCryptoManager.compute_pkp_and_bkp`** (`eet_crypto.py:112-118`). The service must check the certificate before it computes anything.
6. **Clients already handle `eet_status = OFFLINE_PENDING`:** `saleSync.js:20`, the daemon query, and `/status` `pending_offline_sales`. The receipt renderers show FIK only when it is set (`escpos_service.py:1172`, `ReceiptPreviewPaper.jsx:599`). Once `fik` is `NULL`, they print no FIK without any change on the frontend.
7. **`/process-queue` builds its own resend loop** (`routers/eet.py:134-183`). Leaving it as it is would keep C3 open on that path. It becomes a call to `resend_pending_offline_sales()`, which also closes H4 for free.

## 3. Decisions needed from you (defaults in bold)

1. **`celk_trzba` amount.** **Use the amount the customer paid: `total_amount + cash_rounding` (4.00 for a 3.50 cash sale paid as 4).** The alternative is the exact amount (3.50). Confirm this with your accountant. It changes only the `eet_amount` helper.
2. **No valid certificate in the playground environment.** **Refuse to send in every environment, as in production.** An unsigned message to the playground only tests nothing. The alternative is to block only in production.
3. **Fake FIKs already in the database.** **A one-time migration sets `fik_code = NULL` where `eet_status IN ('OFFLINE_PENDING', 'ERROR')`.** A real POK always comes with `EVD_OK`, so no real FIK is touched. Reprints of those receipts then show no FIK. Fake PKP/BKP from sales made without a certificate cannot be told apart from real ones, so they stay.

## 4. Phases

Each phase is one commit with its tests. Write the failing repro first, then the fix. Stop after each phase for review.

### Phase 1: no fabricated codes, no unsigned sends (C1, C2)

1. `eet_soap.py` `send_sale_to_eet`:
   - On a network failure, a non-200 response, or a response without a POK: return `{"status": "OFFLINE_PENDING", "pok": None, "fik": None, "error": ...}`.
   - `overeni_ok` returns `{"status": "VERIFIED", "pok": None}`.
   - Remove the `raise ConnectionError` and both fabricated POKs.
   - A parsed `<Chyba kod≠0>` stays `ERROR` (H2 handles that later).
2. `eet_crypto.py`:
   - Add `certificate_problem(eic_popl, environment) -> str | None`. It returns an error when there is no key, the certificate is expired or not yet valid at send time, the subject CN differs from `eic_popl`, or the environment is production and the issuer contains "playground".
   - `compute_pkp_and_bkp` raises when there is no private key. The simulation branch and `_format_bkp` go away if nothing else uses them.
3. `eet_service.py` `sign_and_submit_sale` and `verify_eet_connection`: call `certificate_problem` first. If it returns an error, send nothing and return `OFFLINE_PENDING` (for verify: `ERROR`) with `pkp = bkp = fik = None` and `error = "CERT: …"`.
4. `verify_eet_connection` returns `SUCCESS` only for `VERIFIED` or `EVD_OK`.
5. Tests in `backend/tests/test_eet_safety.py`, built on the playground `.p12` that is already in the test fixtures, or a generated certificate:
   - unreachable gives no POK
   - no certificate means no HTTP call (mock `requests.post` and assert it is not called)
   - expired certificate
   - DIC mismatch
   - playground certificate in production
   - verify reports an error when offline

   Update the existing tests that expect the fake POK (`test_eet_router_and_daemon.py:77`, `:113`).

### Phase 2: always save the sale (H1)

1. `sales.py` `create_sale`: the call to `sign_and_submit_sale` must never prevent the sale from being saved. Phase 1 already removes the connectivity raise. Wrap the call so that any other exception, such as a missing DIC, becomes `eet_status = "OFFLINE_PENDING"` with the error logged. The sale is then committed, and the daemon retries it.
2. Set `is_sent_to_eet` from the result only: `True` only when the status is `EVD_OK`.
3. Tests:
   - mocked network failure in online mode: HTTP 201, the row exists, `OFFLINE_PENDING`, `fik_code IS NULL`
   - the same for an unexpected exception
   - a replay with the same sale id returns `ALREADY_EXISTS` and does not send to EET again

### Phase 3: identical resends (C3, and H4 as a side effect)

1. `eet_service.py`:
   - Add the helpers `eet_dat_trzby(dt)` (UTC, `…Z`) and `eet_amount(total_amount, cash_rounding)`.
   - `sign_and_submit_sale` takes an explicit `prvni_zaslani` and passes it through to `send_sale_to_eet`, instead of hard-coding `True` (`eet_service.py:81`).
2. `create_sale`: compute the amount with `eet_amount(computed_total, cash_rounding)`, not the client `totalAmount`. Compute `dat_trzby` with `eet_dat_trzby` from the same datetime that is stored. Store `eet_retry_count = 1` when a send was attempted, and `0` when EET is off.
3. `eet_resend_daemon.py`: build the sale data from `sale.total_amount`, `sale.cash_rounding` and `sale.timestamp`. Pass `prvni_zaslani = (sale.eet_retry_count or 0) == 0`, then increment the counter. Do not count attempts refused with a `CERT:` error: nothing was sent, so the next real send is still the first one (review finding from Phase 1). On success, also store `pkp_code` (today only `bkp_code` is stored).
4. `routers/eet.py` `process_offline_queue`, and the shutdown flush in `routers/system.py` (a fourth send path found during Phase 3): replace the body with `resend_pending_offline_sales()`. Keep the response keys `status` and `processed_count`. `synced_sales` becomes a list of sale ids that `resend_pending_offline_sales` returns next to the count. Check the frontend callers of `/process-queue` first. If nothing reads `synced_sales`, drop the key.
5. Tests:
   - capture the XML of the first attempt and of the resend, and assert that `dat_trzby` and `celk_trzba` are equal and that `prvni_zaslani` is true and then false
   - a cash rounding of +0.50 is included in `celk_trzba`
   - `/process-queue` with a failure in the middle commits the earlier successes

### Phase 4: data clean-up and final check

1. `migrations.py`: add `clear_fabricated_fik(engine)`, a single `UPDATE`, run once. It is safe to run again because it only touches rows that are not `EVD_OK`. Call it next to `migrate_pin_settings`, in both call sites. Add a test on a temporary SQLite database.
2. Phase 3 review notes to decide here:
   - Rows queued by an older build that the old daemon never retried have `eet_retry_count = 0` although they were sent once. A one-time `UPDATE` to 1 is possible, but it must not touch rows refused with `CERT:` after the upgrade.
   - `dat_trzby` is computed from the stored wall-clock fields read as UTC. A client timestamp with a non-UTC offset, or a missing one (Prague fallback), gives the wrong instant. The React client always sends `…Z`. Fixing it changes stored timestamps, so it is a separate change.
   - Decision (Phase 4): no change for either note. A legacy row with count 0 is resent once with `prvni_zaslani=true`; the flag is informational and the body stays the same, so the cost is one wrong flag. A one-time `UPDATE` cannot tell those rows from post-upgrade `CERT:` refusals without a new marker. The timestamp issue stays a separate change.
   - `clear_fabricated_fik` runs only from `run_schema_migrations`. `settings_gui.py` calls `migrate_pin_settings` only to check the Admin PIN and never reads sales, so it does not need it.
3. Update `docs/audit/EET_AUDIT.md`: mark C1, C2, C3, H1 and H4 as fixed, and add a section on `docs/ARCHITECTURE.md` if the EET flow is described there.
4. Quality gates: backend unit tests, `npm run test`, `npm run lint`, `npm run build`.
5. Run `/code-review high`, as CLAUDE.md requires for EET and SQLite migrations. Fix or report every finding.
6. Run `record_fix` for #0016 to #0019.

## 5. Out of scope (later batches)

- H2: classify terminal and retryable failures.
- H3: lock around the resend function.
- H5: certificate cache and atomic upload.
- H6: validate the environment, and reject `test="true"` responses in production.
- M1 to M7.

H3 becomes a one-line lock once Phase 3 routes every path through `resend_pending_offline_sales`. It could be added to Phase 3 if you want.

## 6. Session order

1, then 2, then 3, then 4. Phase 2 depends on the non-raising client from Phase 1. Phase 3 changes the same call in `create_sale`. Phase 4 needs everything else to be in place.

At the end of every phase, the agent tells you to run `/compact` and switch to the model and effort for the next phase, then waits.

| Phase | Model | Effort | `/code-review` |
| --- | --- | --- | --- |
| 1 | Opus 5.5 | high | high |
| 2 | Sonnet 5.5 | medium | high (sale payload) |
| 3 | Opus 5.5 | high | high |
| 4 | Sonnet 5.5 | medium | high (SQLite migration) |
