# Register Speed Fixes Plan

Status: done (not committed). Code review medium: 2 findings fixed (change card hidden under modals, cleared on tab switch), 1 skipped (no App-level test).

Goal: make the register faster and safer for the owner's parents. The changes come from a test sale walk at 1366x768: 2 tiles, 1 open-price item, cash from a 500 Kč note, 9 taps.

## Fix 1: Keep the change on screen (issue #0025)

Problem: after a cash sale, the payment modal closes. The success banner shows the total (not the change) and closes after 2.2 s.

Change:
- `src/App.jsx`: new state `lastChange`. `handleCompleteSale` sets it to the change when it is above 0, else `null`. An effect clears it when the cart gets an item.
- `src/components/app/AppModals.jsx`: pass `lastChange` and its dismiss handler to `CheckoutFlashBanner`.
- `src/components/CheckoutFlashBanner.jsx`: show a large "Vrátit zákazníkovi: 152 Kč" card. It has no timer. A tap closes it, and so does the next item put in the cart.
- `src/styles/notifications.css`: style for the change card.

Check: a Vitest test that the card shows the change and does not close by itself.

## Fix 2: Mark the open-price tiles

Problem: open-price tiles show a faded "… Kč" that looks like a missing price.

Change:
- `src/components/presets/PresetTileCard.jsx`: show the new key `presets.tile_enter_price` (CZ "Zadat cenu", VI "Nhập giá", EN "Enter price") instead of "… Kč".
- `src/styles/register.css`: make the dashed chip readable (full opacity).

Check: update `PresetTileCard.test.jsx` to expect the label.

## Fix 3: One clear finish button

Problem: "Dokončit bez tisku" and "Dokončit a vytisknout" have almost the same width.

Change: CSS only in `src/styles/modals.css`. The no-print button gets less width and a smaller font. Printing stays the main action, because the customer must get a receipt.

## Fix 4: Larger cart line text

Problem: on 1366x768 the compact media query shrinks the cart text to 0.82–1.05rem.

Change: `src/styles/register.css`. Make the item name, unit/quantity line and line total larger in the base rules and in the compact media query.

## Gates

`npm run test`, `npm run lint`, `vite build`, check in the browser at 1366x768, then `/code-review` medium.
