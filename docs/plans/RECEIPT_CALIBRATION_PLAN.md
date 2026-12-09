# Receipt calibration (font size and spacing on paper)

## Problem
Settings > Receipt offers only coarse choices for the printed receipt: Font A/B, line
columns, separator spacing in 3 presets, top feed 0–4 lines, bottom feed 1–6 lines.
The line pitch is fixed in code (`LINE_DOTS_FONT_A = 28`, `LINE_DOTS_FONT_B = 21` in
`backend/services/escpos_service.py`, marked "hardware calibration knobs"), so it cannot
be tuned to the shop's printer from the app.

## Decisions (proposed)
- **Line spacing** (ESC 3 n), per font, in printer dots:
  `receiptLineDotsA` 20–60 (default 28), `receiptLineDotsB` 16–50 (default 21).
  The code constants stay as the defaults.
- **Separator spacing** as a number of dots, 0–40: `receiptSeparatorDots`. The 3 presets stay
  as quick buttons (compact 0, standard 6, spacious 16). When the number is unset, the
  saved preset is used, so existing setups print the same.
- **Item text size**: `receiptItemTextSize` normal / tall (double height, same columns).
  The total line is already double size.
- **Top / bottom feed**: widen to 0–10 lines.
- **Preview**: `ReceiptPreviewPaper` follows the same values (dots to px at the paper scale),
  so the screen matches the paper.
- New store_config columns via `backend/migrations.py`, exposed in `routers/config.py`.
- Skipped: left/right margin (GS L / GS W). It narrows the print area under the fixed
  column count and would wrap lines. Add it with a column re-check if needed.

## Phase 2 (one commit)
1. Backend: model columns, migration, config GET/POST, escpos uses the values (fallback to constants).
2. Frontend: Settings > Receipt sliders with dot readout and preset buttons; preview follows.
3. Tests: escpos bytes for ESC 3 n / ESC J n from config; migration; preview spacing; golden files unchanged at defaults.

Verify: frontend and backend tests, lint, build, print preview check, `/code-review high` (SQLite migration).
