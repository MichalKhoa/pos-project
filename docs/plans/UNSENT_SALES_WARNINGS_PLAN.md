# Unsent sales warnings — implementation plan

Source: audit of unsent-sale handling (2026-12-11). Sales the server does not have (`syncState` PENDING / STRANDED / REJECTED, see `src/utils/saleSync.js`) are resent automatically (PENDING only) and shown by the navbar badge, the Z report and the shift widget. Four places still let the cashier lose or leave them without a warning.

## Gaps

| # | Gap | Where |
|---|---|---|
| G1 | Shutdown modal warns only about EET-pending sales on the server (`pendingSyncCount`). Unsent sales are not passed in. The done screen says "Všechny prodeje byly uloženy" even when they are not. | `ShutdownModal.jsx`, `AppModals.jsx:229`, `translations.js` `shutdown.*` |
| G2 | Closing the window or tray "Exit" gives no warning. `beforeunload` checks the cart only. Tray exit calls `std::process::exit(0)`. | `App.jsx:609`, `src-tauri/src/lib.rs:168` |
| G3 | Deleting a sale or "delete all test sales" (admin mode only) removes unsent sales locally with no mention. The sale is then never sent. | `App.jsx:317`, `App.jsx:324` |
| G4 | The "waiting for server" banner is a flash banner. After it fades only the navbar badge remains. | `App.jsx:925` |

G5 (two sync counters, EET-pending vs unsent) is a wording issue. Phase 1 fixes it inside the shutdown modal only. A wider rename is out of scope.

## Design

Reuse `unsentSummary` (`{count, amount}`, `App.jsx:165`) and `unsentSales`. No new state, no new hook.

### Phase 1 — Shutdown modal (G1)
- `AppModals` passes `unsentSummary` and `onOpenUnsent` to `ShutdownModal`.
- `ShutdownModal`: when `unsent.count > 0` show a red block above the EET block: count, amount, "not stored on the server" and a button "Zobrazit seznam" that closes the modal and opens `UnsentSalesModal`.
- Confirm button needs the same tick-box as the Z report (`z_report.unsent_ack`), reusing that pattern, so shutdown with unsent sales is a deliberate act.
- Done screen: when unsent sales remained, show a variant of `done_text` that says they stay on this register and are sent at next start. Keep the current text otherwise.
- i18n: new `shutdown.unsent_*` keys in CZ, VI and EN.
- Tests: `ShutdownModal` with `unsent.count = 0` (no change), `> 0` (warning shown, confirm disabled until ticked, list button calls handler, done text variant).

### Phase 2 — Delete paths (G3)
- `handleDeleteSale`: if the sale `needsSync`, use a stronger confirm text (`dialogs.delete_unsent_sale`: the server does not have this sale, deleting loses it). Danger style stays.
- `handleClearAllTestSales`: count `unsentSales`; when above 0, add the count and amount to the confirm message (`dialogs.purge_sales_unsent`). The type-the-word step already exists.
- No new block: admin mode may need to delete a stuck REJECTED sale. Warn, do not forbid.
- Tests: confirm message differs for unsent vs synced sale; delete still works after confirm.

### Phase 3 — Window close and tray exit (G2)
- Frontend: in `useTauri.js` add `onCloseRequested` via `getCurrentWindow().onCloseRequested`. When `unsentSummary.count > 0`, call `event.preventDefault()` and open `ShutdownModal` (Phase 1 text). Browser fallback: extend the `beforeunload` condition to `cart || unsent`.
- Rust: tray "exit" no longer calls `process::exit` directly. It shows the main window and emits `request-exit` to the frontend. The frontend opens `ShutdownModal`; confirm runs the existing shutdown path. Fallback if the frontend does not answer: not needed, the tray "Open" item and window X still work.
- **Open question for approval:** does the Tauri window run in kiosk mode without an X button, and does `window.close()` in `ShutdownModal` end the app? Check `tauri.conf.json` and the kiosk code before writing Phase 3. If the app is only ever closed through the in-app shutdown button, this phase shrinks to the tray item.
- Tests: JS part with a mocked `getCurrentWindow`. Rust part checked by hand (`cargo check`, tray exit with and without unsent sales). Rust cannot be unit tested here.

### Phase 4 — Lasting cue (G4), optional
- While `unsentCount > 0` and the server is online but the sale is not yet sent, keep the banner text visible as a thin strip below the navbar until the count is 0. Skip if the navbar badge is judged enough. Decide after Phase 1–3.

## Order and checks

1. Phase 1, then Phase 2, then Phase 3 (needs Phase 1 modal), Phase 4 last.
2. After each phase: `npm run test`, `npm run lint`. After Phase 3 also `cargo check` in `src-tauri`.
3. Final: `npm run build`, `/code-review` at `medium`, browser check of the shutdown modal with a forced unsent sale (turn the backend off, make a sale).

## Out of scope
- Auto-sending STRANDED or REJECTED sales. They stay manual on purpose.
- Renaming the EET-pending counter.
- Backend changes. All data already lives on the frontend.
