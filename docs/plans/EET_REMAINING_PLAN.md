# EET Remaining Findings: Implementation Plan (H2, H3, H5, H6, M1 to M7)

Status: APPROVED 2026-11-30 with the default decisions in section 3 (7 and 8 as decided by the owner). Phase 1 committed 2026-11-30 (6796979). Additions from review: create_sale writes a FIRST_SEND audit log so `/offline-queue` shows the EET message (`eet_error`), and a CERT: refusal does not count toward the back-off. Phase 2 committed 2026-11-30 (b010231). Additions: the settings window upload uses the same validate-then-replace helper (`install_certificate`), because it skipped validation before; the cache key also includes the inode and size, and a renewal drops the old entry; `test="1"` counts as a test response; `EET_ENVIRONMENTS` lives in `eet_soap.py` and `eet_service.py` re-exports it. Open from review: refused sales (CERT:/CONFIG:) stay among the 20 oldest in each batch, so 20 or more of them starve newer sales and write 20 audit rows per cycle. Phase 3 committed 2026-11-30 (a1f7d66). Additions and deviations: `eet_identity_problem` takes the three fields an EET message carries (DIČ, `id_provozovny`, `id_pokl`), and the send checks `porad_cis` and the amount next to it; the IČO is checked only on save. A settings save checks the identity only when it changes one of its fields, so other settings still save with an identity stored before these rules. The DIČ is compared with the IČO only when the DIČ changes, because the React form saves one field at a time (correct the IČO first, then the DIČ). Values are trimmed on save; digits must be ASCII. A 422 returns `{field, message}`; the React settings show the message and put the stored value back, so a refused EET switch never looks on. The React form had no `registerNo` input, so only the unused label was removed; `idProvozovny` and `idPokl` are in the EET card of "Zálohy & Systém". A JSON import drops the old placeholder IČO and DIČ. The settings window writes `.env` only after the store config passed its checks. The ADD COLUMN defaults for `id_provozovny` and `id_pokl` are now empty. Phase 4 implemented 2026-11-30, not yet committed. Additions: the banner is a component (`EetDeadlineBanner`) under the navbar with a send button, because a tooltip cannot be seen on a touchscreen; the pending badge turns red at critical and a red badge shows `rejected_sales`. `deadline_level` measures the oldest `OFFLINE_PENDING` sale by its stored timestamp (naive UTC). The response parser forces UTF-8. Warnings go to the audit row of the first send and of a resend through `audit_message`.
Source: [`docs/audit/EET_AUDIT.md`](../audit/EET_AUDIT.md). It follows [`EET_SAFETY_PLAN.md`](EET_SAFETY_PLAN.md) (C1, C2, C3, H1, H4, all done in PR #18).
projectmem: #0020 (H2, H3). The other findings get an issue when their phase starts.
Reference implementation: KasaDoKapsy `EetFailureKind`, `EetDeadlines`, `background_eet_worker.dart`, and the `isValid*` validators.

## 1. Goal

A sale that EET rejects leaves the queue and is shown to the cashier. It no longer blocks newer sales. Only one sender runs at a time. A renewed certificate takes effect at once, and a failed upload never deletes the active one. Only `playground` and `production` are accepted as environments. IČO, DIČ and the EET IDs have one meaning, one validator and no made-up defaults on every screen, receipt and EET message. Invalid data is refused on save and again before it is sent. The cashier sees a warning before the 48 h deadline.

Done means these repros pass as tests:

| Repro | Today | Target |
| --- | --- | --- |
| 3 oldest pending sales get `<Chyba kod="4">` | the daemon stops after them on every cycle, and newer sales are never sent | the 3 sales become terminal `ERROR` and leave the queue, and the newer sales are sent in the same cycle |
| `<Chyba kod="-1">` (temporary server error) | `ERROR`, retried | `OFFLINE_PENDING`, retried |
| Unparseable response or SOAP `Fault` | `ERROR` | `OFFLINE_PENDING`, retried |
| Daemon and `/force-resend` run at the same time | both send the same sale | the second call returns at once and sends nothing |
| Store DIC changed between the first send and the resend | the resend uses the new DIC | the resend uses the DIC, `id_provozovny` and `id_pokl` stored on the sale |
| Renewed `.p12` uploaded with the same name and password | the old certificate stays in use until a restart | the new certificate is used at once |
| Upload with a wrong password and the active file's name | the active certificate file is deleted | the active file is unchanged, HTTP 400 |
| `eetEnvironment = "prod"` | live sales go to the playground | HTTP 422 on save and on upload |
| Production response with `test="true"` or a `-ff` POK | `EVD_OK` | `ERROR`, and no FIK is stored |
| `id_pokl` 21 characters long, or `porad_cis` with `!` | sent and rejected, then retried | not sent, terminal `ERROR` with a `VALIDATION:` message |
| Oldest pending sale is 30 h old | no warning | `/status` reports it, and the cashier sees a warning (24 h) or an alert (44 h) |
| `/verify` with no DIC | HTTP 500 | `ERROR` with a message |
| `/status` with no DIC | shows `CZ00000019` and `11` as configured | shows empty values |
| New install, settings opened | the form shows DIČ `CZ00000019` and IČO `12345678`; the receipt prints `Provozovna: 11` | empty fields; nothing is printed for them |
| Empty IČO, IČO `12345678`, or DIČ `CZ87654321` with IČO `27082440` | saved | HTTP 422 naming the field |
| Empty DIČ with EET off | receipt prints `DIČ: ` with nothing after it | saved; the receipt prints no DIČ |
| EET enabled with an empty `id_provozovny` | saved, and sent to EET as `11` | refused on save |
| Receipt | prints `register_no` ("Pokladna #01"); EET gets `id_pokl` ("1") | prints `id_pokl`, the same value EET gets; `register_no` is gone |

## 2. Facts from the code that shape the plan

1. **Every sender already goes through `resend_pending_offline_sales`** (`eet_resend_daemon.py:16`): the daemon thread, `/process-queue`, `/force-resend` and the shutdown flush. H3 is one module-level lock in that function.
2. **The daemon queue query is `is_sent_to_eet == False OR eet_status == 'OFFLINE_PENDING'`** (`eet_resend_daemon.py:24-26`, and the same filter for the count in `routers/eet.py:42-44`). `ERROR` rows match through `is_sent_to_eet == False`. Selecting `eet_status == 'OFFLINE_PENDING'` only removes terminal rows from the queue. `DISABLED` sales have `is_sent_to_eet = True` and are not affected.
3. **The daemon never writes the new status on a failure** (`eet_resend_daemon.py:80-81`). A row stays `OFFLINE_PENDING` or `ERROR` whatever the server said. The fix sets `sale.eet_status` from the result.
4. **The failure class is visible in one place.** `parse_response` sees the `kod` (`eet_soap.py:315-321`). `send_sale_to_eet` turns everything else into `OFFLINE_PENDING`. Today a parse error and a SOAP `Fault` also land in `chyba_msg` and become `ERROR`. EET codes: `kod = -1` is a temporary server failure; `kod > 0` is a rejection of this message.
5. **The resend takes the store identity from today's config** (`eet_resend_daemon.py:37-48`), although `create_sale` stores `eic_popl`, `id_provozovny` and `id_pokl` on the sale (`sales.py:1032-1034`). A config change between attempts changes the message, which is the C3 problem again on three fields.
6. **The certificate cache key is `path:password`** (`eet_service.py:43`). Adding the file's `mtime_ns` to the key, and not caching a manager that failed to load, fixes the renewed-certificate case and the cached failure. No explicit cache clearing is needed.
7. **The environment is set in three places:** `upload-cert` (`routers/eet.py:83`), `PUT /config` (`routers/config.py:216`), and `settings_gui.py:207`. All three need the same check. `EETSoapClient` maps any other value to the playground (`eet_soap.py:35`).
8. **The XSD is in the repo** (`docs/eet_docs/EETXMLSchema.xsd`), but it is not bundled in the PyInstaller build. A few regex and range checks in Python cover the rules that matter (audit M1), as KasaDoKapsy does.
9. **The service invents defaults that reach EET.** `sign_and_submit_sale`, the daemon and `/verify` fall back to `id_provozovny = "11"` and `id_pokl = "1"` (`eet_service.py:59-60`, `eet_resend_daemon.py:40-42`). In production, an empty `id_provozovny` is sent as `11`. Phase 3 turns an empty value into a `VALIDATION:` refusal.
10. **M2 is mostly fixed.** Phase 3 of the safety plan added `eet_dat_trzby`, which converts an aware value to UTC. What remains is a naive client timestamp, which `parse_iso_timestamp` reads as Prague time. The React client always sends `…Z`, so this stays out of scope (decision 9).
11. **`eet_mode` is used only by the backend** (`sales.py:936-937`, `eet_resend_daemon.py:46`). No frontend code reads it. The EET 1.0 text "Zjednodušený neonline režim" is in three renderers: `escpos_service.py:1169`, `ReceiptPreviewPaper.jsx:597`, and `receiptHtmlGenerator.js:477`.
12. **The frontend reads `pending_offline_sales` from `/status`** (`useOfflineSync.js:19`, `:119`). New fields can be added next to it without breaking that reader.
13. **`lxml` is already a dependency.** A parser with `resolve_entities=False` and `no_network=True` covers M5 without adding `defusedxml`.
14. **The same field has different made-up defaults in different places:**
    - DIČ: `CZ12345678` in the model (`models.py:79`) and in Diagnostics (`DiagnosticsSection.jsx:238`), but `CZ00000019` in `/eet/status` and `/verify` (`routers/eet.py:49-50`, `:65-66`).
    - IČO: `12345678` in the model and in Diagnostics.
    - `id_provozovny = "11"` and `id_pokl = "1"` in the model, `/config`, `settings_gui.py`, `SettingsView.jsx`, the EET router, the service, the daemon, and all three receipt renderers.

    A new install therefore shows and prints IDs nobody entered.
15. **The React settings load the DIČ from `/eet/status`** (`SettingsView.jsx:149`), and that endpoint returns `CZ00000019` when the DIČ is empty. The store form then shows a fake DIČ as if it were saved. The same code puts `id_provozovny` and `id_pokl` in snake_case keys that `PUT /config` does not accept (it expects `idProvozovny`, `idPokl`).
16. **The EET IDs can be edited only in the settings window** (`settings_ui/index.html:865`, `:870`). The React settings have no field for them. `IMPORT_SKIPPED_KEYS` already treats them as per-machine values (`SettingsView.jsx:47-50`).
17. **Two register identifiers.** `register_no` ("Pokladna #01") is printed on the receipt, and its React label says "(id_pokl)" (`translations.js:853`). EET receives the separate `id_pokl` ("1"). The receipt and the EET message name the register differently.
18. **Nothing validates IČO or DIČ on save.** `PUT /config` (`config.py:203-204`) and `settings_gui.py:197-198` store any string. The only IČO check is in the ARES lookup (8 digits, no check digit, `system.py:860`). The DIČ label says "(volitelné)", but EET needs it.

## 3. Decisions needed from you (defaults in bold)

1. **What happens to a rejected sale (H2).** **It becomes terminal `ERROR` and leaves the queue. `/offline-queue` lists it with the EET message. `POST /force-resend?include_rejected=true` puts every `ERROR` row back to `OFFLINE_PENDING` once, after you fix the config.** The alternative is to never resend a rejected sale.
2. **Existing `ERROR` rows.** **No migration.** They leave the queue as soon as the new query ships. They are still visible in `/offline-queue` and can be resent with decision 1.
3. **A second sender while one is running (H3).** **It returns at once with `processed_count = 0` and `status = "BUSY"`.** The alternative is to wait for the lock, which can hold an HTTP request for up to 20 × 3 s.
4. **Stored invalid environment values (H6).** **A migration changes any value other than `playground` or `production` to `playground` and logs it.** This keeps today's behaviour: such values already send to the playground. The alternative is to set `eet_enabled = 0` for those stores.
5. **Receipt text without a FIK (M4).** **Replace "Zjednodušený neonline režim" with "EET: čeká na odeslání" and keep PKP. Drop "Běžný online režim" and print only "EET 2.0" when a FIK is present. Keep BKP on the receipt until your accountant confirms it can go.** Confirm the wording with your accountant: this is legal receipt content.
7. **`register_no` and `id_pokl` (fact 17).** Decided 2026-11-30: **use `id_pokl` only.** It replaces `register_no` on every screen and receipt. `register_no` is no longer read or written; the column stays in the database.
8. **IČO and DIČ.** Decided 2026-11-30: **the seller's IČO is required. The DIČ is optional, because not every seller has one.** EET still needs a DIČ in every message (`dic_popl`), so the DIČ becomes required only when EET is enabled. A DIČ that is given and is `CZ` + 8 digits must match the IČO. A DIČ with 9 or 10 digits belongs to a person (birth number), so it is not compared. The customer's IČO and DIČ on invoices are a separate subject and keep their current rules.
9. **Out of scope:** M2 remainder (naive non-UTC timestamps), M5 response signature check (KasaDoKapsy does not do it either), M6 authentication (tracked as audit C1, Batch G), and #0015 `roundCZK` (not EET).

## 4. Phases

Each phase is one commit with its tests. Write the failing repro first, then the fix. Stop after each phase for review.

### Phase 1: queue correctness (H2, H3, #0020)

1. `eet_soap.py`:
   - `parse_response` returns `kod` as an integer next to `chyba_msg`. A parse error sets `parse_error` instead of `chyba_msg`. A `Fault` element sets `parse_error` too.
   - `send_sale_to_eet` returns `ERROR` only for `kod > 0`. `kod = -1`, a parse error, and a `Fault` return `OFFLINE_PENDING` with the message in `error`.
2. `eet_resend_daemon.py`:
   - Add `_send_lock = threading.Lock()`. `resend_pending_offline_sales` calls `acquire(blocking=False)`. When the lock is busy, it returns 0 and logs once (decision 3). Release the lock in `finally`.
   - Query only `eet_status == 'OFFLINE_PENDING'`, oldest first, 20 at a time.
   - Build `store_dict` identity from the sale: `sale.eic_popl`, `sale.id_provozovny`, `sale.id_pokl`. Fall back to the config only when the column is empty (rows from older builds).
   - After every send, set `sale.eet_status` from the result. Count only `OFFLINE_PENDING` results toward the 3-failures back-off. A terminal `ERROR` does not count, so the batch moves on.
3. `routers/eet.py`:
   - `/process-queue` and `/force-resend` pass `BUSY` through when the lock is taken.
   - `/force-resend?include_rejected=true` sets `ERROR` rows to `OFFLINE_PENDING` before the resend (decision 1).
   - The `/status` pending count uses the same `OFFLINE_PENDING` filter. Add `rejected_sales` with the `ERROR` count.
4. Tests in `backend/tests/test_eet_queue.py`:
   - three `kod=4` rows followed by one good row: the good row is `EVD_OK` after one call
   - `kod=-1`, a parse error and a `Fault` stay `OFFLINE_PENDING`
   - a second call while the lock is held returns 0 and makes no HTTP call
   - a config DIC change after the first send: the resend uses the stored DIC
   - `include_rejected` requeues `ERROR` rows

   Update the existing daemon tests in `test_eet_router_and_daemon.py` that expect the old query.

### Phase 2: certificate and environment (H5, H6)

1. `eet_service.py` `get_crypto_manager`: add `os.stat(path).st_mtime_ns` to the cache key. Do not cache a manager whose certificate failed to load.
2. `routers/eet.py` `upload-cert`:
   - Write the upload to `CERTS_DIR/.<name>.upload` first.
   - Load it with a new `EETCryptoManager`, not through the cache.
   - On success, `os.replace` it onto the final name. On failure, delete only the temporary file.
3. Environment check:
   - Add `EET_ENVIRONMENTS = ("playground", "production")` in `eet_service.py`.
   - `upload-cert`, `PUT /config` and `settings_gui.py` return HTTP 422 (or the GUI error) for any other value.
   - `EETSoapClient.__init__` raises `ValueError` for any other value. `sign_and_submit_sale` turns that into a refusal with `CONFIG:`, which is not counted as a send.
   - Migration `normalize_eet_environment(engine)` for decision 4, called from `run_schema_migrations`.
4. Production response check in `send_sale_to_eet`: when the environment is production, a `test="true"` attribute on the response header, or a POK that ends in `-ff`, returns terminal `ERROR` with no POK.
5. Tests:
   - renewed certificate with the same name and password gives the new expiry date
   - a failed upload keeps the active file
   - a failed load is not cached
   - `"prod"` is refused in all three setters
   - the migration maps `"prod"` to `playground` and leaves `production` alone
   - a production response with `test="true"` is refused

### Phase 3: one store identity, one validator, no fake defaults (M1, M7, facts 14 to 18)

1. New `backend/services/store_identity.py`, the single validator for both the settings and the EET send:
   - `ico_problem(ico)`: 8 digits and the mod-11 check digit.
   - `dic_problem(dic)`: `^CZ\d{8,10}$`.
   - `dic_ico_problem(ico, dic)`: when a DIČ is given and is `CZ` + 8 digits, those digits must equal the IČO (decision 8).
   - `id_provozovny_problem`: an integer from 1 to 999999999, with no leading zero (XSD `IdEvidJednotkyType`).
   - `id_pokl_problem`, `porad_cis_problem`: 1 to 20 and 1 to 25 characters from `[0-9a-zA-Z.,:;/#\-_ ]`.
   - `eet_identity_problem(config)`: runs all of the above and returns the first problem, or `None`.
2. Settings save (`PUT /config` and `settings_gui.py`, one shared helper):
   - The seller's IČO is required and must pass its check. An empty or invalid IČO returns HTTP 422 with the field name.
   - The DIČ may be empty. A DIČ that is given must pass its check and match the IČO (decision 8).
   - With EET enabled, `dic`, `id_provozovny` and `id_pokl` are required. Enabling EET with an incomplete identity is refused.
   - The React DIČ label keeps "(volitelné)" and adds that EET needs it.
3. One register field, `id_pokl` (decision 7):
   - The React store settings and the settings window show one register field, saved as `idPokl`. Remove the `registerNo` inputs (`settings_ui/index.html:661`) and the `register_no` label in CZ, VI and EN.
   - Add the EET fields `idProvozovny` and `idPokl` to the React EET settings. They are saved under those camelCase keys, like the settings window does.
   - Every receipt and preview prints `id_pokl` where it printed `registerNo` today: `escpos_service.py:850`, `ReceiptPreviewPaper.jsx:338`, `receiptHtmlGenerator.js:288` and `:408`, `DiagnosticsSection.jsx:241`.
   - The receipts print `DIČ:` only when a DIČ is set: `escpos_service.py:838`, `:890`, `ReceiptPreviewPaper.jsx:184`, `:330`, `receiptHtmlGenerator.js:286`, `:402`.
   - `IMPORT_SKIPPED_KEYS` keeps `idPokl`; drop `registerNo` from the config API and the settings window.
   - `SettingsView` stops reading `dic`, `id_provozovny` and `id_pokl` from `/eet/status`. It reads them from `/config` only.
4. Remove the invented values everywhere:
   - model defaults `ico = "12345678"`, `dic = "CZ12345678"`, `id_provozovny = "11"`, `id_pokl = "1"` become empty
   - `/status` (`CZ00000019`, `11`, `1`), `/verify`, `/config` GET and `settings_gui` GET (`11`, `1`)
   - the service and the daemon (`11`, `1`)
   - the receipt fallbacks: `'11'` in `escpos_service.py:851`, `ReceiptPreviewPaper.jsx:338`, `receiptHtmlGenerator.js:80`; `'12345678'` and `'CZ12345678'` in `DiagnosticsSection.jsx:238`
   - `SettingsView.jsx:74-75`

   An empty field prints nothing on the receipt.
5. Migration `clear_placeholder_identity(engine)`: sets `ico` to empty where it is exactly `12345678`, and `dic` where it is exactly `CZ12345678`. The IČO fails its own check digit, so it is never a real value. `id_provozovny = "11"` and `id_pokl = "1"` stay, because they can be real.
6. EET pre-flight in `sign_and_submit_sale`, after `certificate_problem`:
   - `eet_identity_problem` plus the amount rule: `|celk_trzba| < 100 000 000`, and `-0.00` is sent as `0.00`.
   - A problem returns terminal `ERROR` with `VALIDATION: …`. Nothing is sent and the attempt is not counted.
7. `/verify` with no DIC returns `ERROR` with a message instead of HTTP 500.
8. `create_sale` ignores a client `receiptNumber` that fails the `porad_cis` rule and assigns the next number.
9. Tests:
   - backend: one per rule, including the IČO check digit (`12345678` fails, `27082440` passes); 422 from both save paths; the migration; the empty `id_provozovny` refusal; `/verify` and `/status` with no DIC
   - frontend: the EET ID fields save; an empty DIČ shows empty in the settings and is not printed; the receipt shows `id_pokl`

### Phase 4: operator visibility and response safety (M3, M5)

1. `/status` adds `oldest_pending_at` and `deadline_level`: `ok`, `warn` from 24 h, `critical` from 44 h.
2. Frontend: `useOfflineSync` reads the two fields. The status bar shows a warning at `warn` and an alert at `critical`, with texts in CZ, VI and EN. It also shows the `rejected_sales` count from Phase 1.
3. `parse_response` switches to `lxml_etree.fromstring` with a parser that sets `resolve_entities=False` and `no_network=True`.
4. Store `Varovani` warnings in the audit row's `error_message` on `EVD_OK`.
5. Tests:
   - backend: the deadline levels at 23 h, 25 h and 45 h; an XML entity in a response is not expanded; warnings are stored
   - frontend: the banner renders at each level

### Phase 5: EET 1.0 leftovers (M4)

*Status: implemented 2026-11-30, not yet committed. The golden receipt files hold no EET block, so they did not change. `test_receipt_eet_text.py` and `receipt_eet_text.test.jsx` cover the new text.*

1. Receipt text per decision 5 in all three renderers. Update the golden receipt files.
2. Remove `eet_mode` and `offline_mode` from the store dicts in `sales.py` and the daemon. The column stays in the database.
3. Mark the `eet_mode` model comment as unused.
4. Run the quality gates, then update `docs/audit/EET_AUDIT.md` (status lines and the comparison table) and `docs/ARCHITECTURE.md` section 7.3.

## 5. Session order and settings

Run phase 1, then 2, 3, 4, 5. Phase 3 depends on the terminal `ERROR` path from Phase 1. Phase 4 shows the `rejected_sales` count that Phase 1 adds. Phase 5 is independent, but it changes golden files, so it goes last.

At the end of every phase, the agent tells you to run `/compact` and switch to the model and effort for the next phase, then waits.

| Phase | Model | Effort | `/code-review` |
| --- | --- | --- | --- |
| 1 | Opus 5.5 | high | high (EET service) |
| 2 | Opus 5.5 | high | high (EET service, SQLite migration) |
| 3 | Opus 5.5 | high | high (EET service, sale payload, SQLite migration) |
| 4 | Sonnet 5.5 | medium | high (EET service) |
| 5 | Sonnet 5.5 | medium | medium |
