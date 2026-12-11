# User manual for the shop owners: interactive guide for everyday sales

Goal: the owner's parents can run a normal sales day alone. The manual lives
inside the app, shows the real screen, and is built so an AI helper can plug in
later. A one-page printed cheat sheet backs it up.

Status (2026-12-11): Phases 0 to 3 done and merged. Phase 4 (practice mode) and
Phase 5 (one real shift with the parents) are deferred; the owner will do them later.
Phase 6 (AI helper) is not started. Done: Vietnamese cheat sheet and term list in
`docs/manual/`, help engine, 10 lessons and 6 trouble cards, Czech UI text moved
into `translations.js`, park-cart crash fix.

## Who it is for

- Two people, not technical, working at a touchscreen Windows PC at the counter.
- **Decision (2026-12-11): Vietnamese only.** The manual (lessons, drawer, cheat
  sheet) ships in Vietnamese. No English. Czech is best effort and for reference
  only: the owner uses it to check and fix the Vietnamese meaning. Parents never
  need to see it.
- Keep the manual out of `src/i18n/translations.js`. The parity test
  (`src/__tests__/translation_keys.test.js`) forces identical keys in cs, vi and en,
  and `t()` falls back to Czech, so manual text there would force Czech and English
  for every string. Manual text lives in its own Vietnamese file instead.
- The app screen itself stays in the app language the parents already use.
  Lessons name buttons by the Vietnamese label they see on screen (read from
  `translations.vi`, so a renamed button never leaves a stale lesson).
- Shop already switched off unused features (inventory, weighted items, price
  check, Pohoda). Manual covers only what is on; lessons check the store config
  flags before they show.

## Task inventory (what the manual must teach)

Everyday, in this order of importance:

1. Sell an item from a tile (tap, repeat tap, quantity multiplier).
2. Sell something not on a tile: keypad amount, open-price item (`ManualKeypad`,
   `CustomItemModal`, `OpenPriceModal`).
3. Fix the cart: change quantity, remove a line, clear the cart and undo the clear.
4. Discount: per line and whole cart (`DiscountModal`).
5. Take payment: cash with change shown (`CashPaymentPanel`, `CheckoutFlashBanner`),
   card (`CardPaymentPanel`, Ingenico terminal), QR, split payment.
6. Receipt: print or skip, reprint from history.
7. Hold a customer: park the cart, serve another, restore (`ParkedCartsDrawer`).
8. Customer returns goods: refund from history (`RefundModal`).
9. Cash drawer: open it, record money in or out (`CashDrawerMovementModal`).
10. End of day: daily summary, Z report, shutdown (`ZReportModal`, `ShutdownModal`).

Trouble, as short "if this happens" cards:

- Receipt printer silent or out of paper.
- Banner "unsent sales" or pending sync (`UnsentSalesModal`): what is safe to ignore, when to call the owner.
- Card terminal does not answer.
- Rang up a wrong sale.
- Screen locked (`LockScreenModal`).
- Text too small (Settings > Layout text size and zoom).

Out of scope: Settings, catalogue editing, EET, certificates, technician mode.
Those stay with the owner.

## Format: three layers, one content source

All layers read from one lesson file, so wording is written once and the AI can
use the same data later.

| Layer | What parents see | Build cost |
|---|---|---|
| A. Cheat sheet | One laminated A4 page, big pictures, 10 steps, in two languages | low |
| B. Guided lessons in the app | Help button; lesson list; "Show me" highlights the real buttons in order | medium |
| C. Practice mode | Same register, banner "PRACTICE", sales go nowhere; app checks the task was done | medium |
| D. AI helper (later) | Ask in own words, get an answer, or have the app run the matching lesson | later |

Recommendation: build A first (one day, useful at once), then B, then C. D needs
only the hooks listed below, nothing more now.

## Design

### Lesson data (`src/data/helpLessons.js`, new)

```js
{ id: 'sell-from-tile',
  title: { vi: 'Bán một món hàng', cs: 'Prodej položky' },
  requires: null,                       // or a store config flag, e.g. 'inventoryEnabled'
  steps: [
    { target: '[data-testid="preset-tile"]', text: { vi: '...', cs: '...' }, advanceOn: 'cartChanged' },
    { target: '[data-testid="cart-pay-button"]', text: { vi: '...', cs: '...' }, advanceOn: 'modalOpen:payment' } ] }
```

- Each text has `vi` (shown) and an optional `cs` (never shown to parents; only
  for the owner to check what the Vietnamese is meant to say). A missing `cs` is fine.
- No `en`. A lesson without `vi` fails a small test, so no step shows empty.

- Reuse the 56 existing `data-testid` anchors first. Add `data-tour` only where none exists.
- Steps advance on real app events (cart changed, modal opened), not on a "Next" tap,
  so the parent does the action, not the guide. A "Next" fallback stays for read-only steps.
- Text stays in `helpLessons.js`, not `translations.js` (see "Who it is for").
  Fixed labels such as the "?" button and "Stop" are plain Vietnamese constants in
  `src/components/help/`.

### Guide engine (`src/components/help/`, new)

- `HelpButton` in `Navbar.jsx`: always visible "?" , large touch target.
- `HelpDrawer`: lesson list, grouped "Selling", "Closing the day", "Problems".
- `CoachMark`: dim overlay with a hole over the target, one short sentence, pointing
  arrow, "Stop" button. About 150 lines, no new dependency (project has none for this).
- `useHelp` hook: `startLesson(id)`, `stopLesson()`, `currentContext()` (active tab, open modal).
  The AI later calls these same functions.
- Target missing (layout differs, modal not open): step shows its sentence in a
  centred card instead of pointing. Never blocks.

### Practice mode

- Switch in the help drawer; red banner "PRACTICE, nothing is saved" on every screen.
- Single guard at the top of `handleCompleteSale` (`src/App.jsx:809`): in practice
  mode skip `createSaleBackend`, receipt number counter (`last_receipt_seq`), print,
  drawer pulse, EET, and shift totals. Show the normal "paid" screen so parents see
  the real result.
- Must be airtight: a practice sale in the DB or on the EET queue is a real tax
  problem. One test per side effect (no POST, no print call, no storage write).
- Practice cart and parked carts held in memory only; leaving practice clears them.
- Pay with card in practice: stub terminal answer, never call the Ingenico client.

### Printed cheat sheet

- `docs/manual/cheatsheet.vi.md` rendered to A4 PDF, Vietnamese only; screenshots
  taken from the running app (same warm theme the parents see). A Czech copy is
  optional, only if the owner wants it for checking.
- Same ten steps as the lesson list, one picture and one line each.

### AI hooks (build only the seams now)

- Lesson data (`helpLessons.js`) is plain data: an AI can read them as its knowledge base.
- `useHelp().currentContext()` tells the AI what screen the parent is on.
- `startLesson(id)` is the only action the AI gets: it can show, not do. It never
  taps pay, refunds or deletes. Parents confirm every real action themselves.
- Later choice (not now): cloud model (needs internet, key, cost) or local model
  (offline, heavier PC). Voice input in Vietnamese is the likely best value.
  Do not send sale data or customer data to the model.

## Phases

Each phase ends with: quality gates (`npm run test`, `npm run lint`, `npm run build`),
`/code-review` (medium; high for Phase 4), then a handoff note per the phase-handoff
rule (compact, switch model and effort).

| Phase | Work | Verify | Model, effort |
|---|---|---|---|
| 0 | Confirm open questions; walk the register once and list real steps and screen names | owner signs off task list | Sonnet, low |
| 1 | Cheat sheet in Vietnamese, with screenshots; agree the Vietnamese shop terms | owner and parents read it; they find any step unclear | Sonnet, medium |
| 2 | Lesson file, `useHelp`, `CoachMark`, `HelpButton`, `HelpDrawer`; lessons 1 to 3 (tile sale, keypad sale, fix cart) | tests for step advance and missing target; checked in browser in Vietnamese at text size 160%; a test that every step has `vi` | Sonnet, medium |
| 3 | Lessons 4 to 10 and the "if this happens" cards, gated by config flags | each lesson runs end to end in browser; `vi` test passes | Sonnet, medium |
| 4 | Practice mode and its guard | tests prove no network, print, drawer, storage or EET side effect; real sale after practice still numbers correctly | Opus, high |
| 5 | Sit with the parents for one real shift; fix wording and ordering from what they get stuck on | their feedback list closed | Sonnet, low |
| 6 | (Later) AI helper on top of the hooks | separate plan | decide then |

Phase 4 is the only risky one. If it is not worth that risk, drop it: Phases 1 to 3
already give a guided manual on the real screen, and parents practise with a tiny
real sale they refund. Owner decides after Phase 3.

## Files touched

New: `docs/manual/*`, `src/data/helpLessons.js`, `src/components/help/*`,
`src/hooks/useHelp.js`, tests under `src/__tests__/help_*.test.jsx`.
Edited: `src/components/Navbar.jsx` (button),
`src/App.jsx` (practice guard, Phase 4 only), `docs/ARCHITECTURE.md` (new component group),
`CLAUDE.md` test counts.
No backend change in Phases 1 to 3. No new dependency.

## Known issues found by Phase 1 (2026-12-11)

1. **Crash when restoring a parked cart (blocks lesson 7 and cheat sheet step 7).**
   Parking a cart, then tapping "Khôi phục (1)" shows "Objects are not valid as a
   React child (found: object with keys {_reactName ...})". Cause: `Cart.jsx` park
   button has `onClick={onParkCart}`, so the click event arrives as `customNote` in
   `parkCurrentCart(customNote = '')` (`src/hooks/useCart.js:245`) and is stored as
   `note`; the parked-carts modal then renders `{holdItem.note}`. The bad note is
   also saved to localStorage `parked_carts`, so the crash can come back after a
   reload. Fix, three parts:
   - `Cart.jsx`: `onClick={() => onParkCart()}`.
   - `useCart.js`: keep `note` only when `typeof customNote === 'string'`; on load,
     reset any non-string `note` in saved `parked_carts` to `''`.
   - Tests: Cart park click calls `onParkCart` with no argument
     (`keypad_cart_presets.test.jsx` only checks the call count today); `useCart`
     test for an event passed as note, and for a saved cart with an object note.
   Owner: Phase 3 session (lesson 7 cannot run in the browser without it).
2. **Cash in/out button only in the 3-column register.** Step 9 uses "± Két tiền",
   which exists only in `layout-three-column`; the default is two-column.
   **Decision (2026-12-11): the parents start on the 3-column layout.** Write and
   screenshot the cheat sheet and all lessons for 3-column (keypad in the left
   column). Lessons that need a layout-specific button get a `requires` on the
   register layout, so they stay hidden on 2-column instead of pointing at a missing
   button. The owner sets the shop PC to 3-column in Settings > Layout.
3. **Hard-coded Czech in the Vietnamese UI:** fixed in Phase 3, Part A.
4. **Cheat sheet leftovers** after Phase 3: step 10 button labels, step 7 once the
   crash is fixed, broken bold in the "Khi có sự cố" box, History and receipt
   screenshots from a real test sale.

## Open questions

1. ~~Language~~ Decided: Vietnamese only, Czech optional for reference. Still open:
   who checks the Vietnamese wording, you or the parents? A machine draft needs a
   native read before it ships (shop words like "storno", "Z report", "paragon"
   need agreed terms).
2. Which payments do they really use daily: cash and card only? (QR tab stays on but may need no lesson.)
3. Do they refund, park carts, or apply discounts often enough to deserve a lesson now,
   or only a cheat-sheet line?
4. Printed sheet: laminated A4 at the counter wanted? (Vietnamese only.)
5. Practice mode: worth the risk (Phase 4), or stop after Phase 3?
6. AI later: cloud or local, typed or voice? Only affects Phase 6, no decision needed now.
