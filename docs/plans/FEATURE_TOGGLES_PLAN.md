# Feature toggles: turn off features the shop does not use

Goal: hide QR payments by email, Pohoda export, stock/inventory, price check
and weighted (kg) items without deleting code, so any of them can come back with a switch.
Technician access stays as it is. The QR payment tab stays (owner decision).

## Current state (checked 2026-12-09)

| Feature | Switch today | State in `backend/data/pos_store.db` |
|---|---|---|
| Stock / inventory | `store_config.inventory_enabled` (Settings > Layout) | off (0) |
| Bank email listener (QR verification) | starts only when `BANK_EMAIL_USER` / `BANK_EMAIL_PASS` are set | off (env empty) |
| QR payment tab in `PaymentModal.jsx` | none, always shown | shown |
| Pohoda XML export button in `SalesHistoryView.jsx` | none, always shown | shown |
| Price check button (`QuickPresetGrid.jsx`) and shortcut (`usePosKeyboardShortcuts.js`) | none, always shown | shown |

## Phase 1: new switches (one pattern, copied from `inventory_enabled`)

For each new flag:
- `backend/models.py`: `Column(Boolean, default=False)` on `StoreConfig`.
- `backend/migrations.py`: add column, `BOOLEAN DEFAULT 0`.
- `backend/routers/config.py`: field on the POST model, value in GET, save on POST.
- `src/data/initialData.js`: default `false`.
- `src/components/settings/LayoutSection.jsx`: toggle row next to inventory.
- `src/i18n/translations.js`: label and description in CZ, VI, EN.

Flags:
- `pohoda_export_enabled` / `pohodaExportEnabled`: hides the button in
  `SalesHistoryView.jsx`. The `/sales/export/pohoda` route returns 404 when off.
- `price_check_enabled` / `priceCheckEnabled`: `App.jsx` passes
  `onTogglePriceCheck` only when on, so the button and the shortcut both go away
  (both already check for `null`).
- `weighted_items_enabled` / `weightedItemsEnabled`: hides the unit picker and
  the "weighted" checkbox in `PresetModal.jsx`, so new items are always pieces
  (`ks`). `QuickPresetGrid.jsx` and the scan path in `App.jsx` open
  `WeightEntryModal` only when on. Today the DB has 0 weighted presets.
  Cart, receipt and history code that reads `unit`/`is_weighted` stays, so old
  sales still print right.

No change for inventory or the email listener: both are already off.

## Phase 2: tests and gates

- Backend: config GET/POST round trip for each flag; Pohoda route 404 when off.
- Frontend: button hidden when the flag is off, shown when on.
- `npm run test`, `npm run lint`, `npm run build`, backend unittest.
- `/code-review` medium (touches a SQLite migration).
- Update `docs/ARCHITECTURE.md`.
