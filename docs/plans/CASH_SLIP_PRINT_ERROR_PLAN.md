# Cash Movement Slip: Show Print Errors Without Double Recording

Status: design, awaiting approval.

## Problem

`CashDrawerMovementModal.handleSubmit` (src/components/cash/CashDrawerMovementModal.jsx:84) does two steps:

1. `recordCashMovement()` saves the movement (POST /cash/movement). The movement is committed.
2. `printCashMovementSlip()` prints the slip (POST /cash/print-movement-slip).

`printCashMovementSlip` (src/api/posApi.js:1627) never throws. On failure it returns
`{ success: false, error }`. The modal ignores the result, calls `onMovementRecorded` and closes.
The cashier sees nothing and has no paper slip to sign.

A naive "Retry" button that re-runs `handleSubmit` would call step 1 again and record the
movement twice, so the expected cash in the drawer would be wrong.

## Design

Split the modal into two states. Once the movement is saved, the modal can only print, never save again.

### State

Add one state value: `savedMovement` (null, or the slip data of the movement that is saved).

- `null`: normal form. Submit saves and then prints (as today).
- set: the movement is in the database. The form is locked. Only "Print again" and "Close" are available.

### Flow

```
Submit
  recordCashMovement()            fails  -> show save error, form stays editable (as today)
  onMovementRecorded(res)         shift totals update at once, even if print fails later
  if printSlip off                -> close
  slip = {type, amount, reason, shift_number, created_at}
  printCashMovementSlip(slip)
    success                       -> close
    failure                       -> setSavedMovement(slip), setPrintError(error), stay open

Print again (only when savedMovement is set)
  printCashMovementSlip(savedMovement)   same data, no save call
    success                       -> close
    failure                       -> update printError

Close / Escape / backdrop         -> close (movement already saved, nothing lost)
```

`onMovementRecorded` moves up to run right after the save. Today it runs only after the print,
so a print failure would leave the shift totals on screen stale.

### Screen when print fails

Same pattern as the Z report print error (ZReportModal.jsx:264):

- Red `role="alert"` box: "Pohyb byl uložen, ale doklad se nevytiskl: <error>.
  Zkontrolujte tiskárnu a stiskněte Vytisknout znovu."
- The type tabs, keypad, reason field, print checkbox and the submit button are disabled or hidden.
- Footer: "Vytisknout znovu" (primary) and "Zavřít".
- "Vytisknout znovu" is disabled while a print request runs (no double slip from a double tap).

The words "Pohyb byl uložen" matter: the cashier must know the money is recorded and must not
enter it again by hand.

### Slip time

Today the slip takes the backend's current time. A reprint five minutes later would print the
wrong time. Send `created_at` from the saved movement, formatted `dd.MM.yyyy HH:mm` in local time.
Gotcha: the backend returns `datetime.utcnow().isoformat()` with no `Z`. Parse it as UTC
(append `Z`) before formatting, or the time is off by 1–2 hours.

### No backend change

The existing endpoint already returns HTTP 500 with the printer error, and `printCashMovementSlip`
already turns that into `{ success: false, error }`. The `print_slip` field sent to
POST /cash/movement is unused by the backend; leave it.

`SIMULATED` (no physical printer configured) stays a success, same as receipts.

## Rejected alternative

Backend endpoint `POST /cash/movement/{id}/print-slip` that reads the movement from the database.
It is idempotent by construction and takes the time and shift number from the database. It needs a
new route, a lookup, and tests, for the same result the client-side state gives. Add it later if a
reprint from a movement history screen is needed (no such screen exists today).

## Files

- `src/components/cash/CashDrawerMovementModal.jsx`: `savedMovement`, `printError`,
  `isPrinting` state; split submit; reprint handler; locked form; alert box.
- `src/i18n/translations.js`: `cash.slip_print_failed`, `cash.slip_print_failed_hint`,
  `cash.print_again` in CZ, VI, EN.
- `src/__tests__/cash_shift.test.jsx`: tests below.

## Tests (Vitest, cash_shift.test.jsx)

1. Print fails: alert shows the error, modal stays open, `onMovementRecorded` called once,
   `recordCashMovement` called once.
2. Print fails, then "Vytisknout znovu" succeeds: `printCashMovementSlip` called twice with the same
   data, `recordCashMovement` still called once, modal closes.
3. Print fails, then "Zavřít": modal closes, no second save.
4. Save fails: save error shown, print not called (existing behaviour kept).
5. Slip data has `created_at` formatted from the UTC movement time.

## Quality gates

`npm run test`, `npm run lint`, `npm run build`, then `/code-review` at medium effort.
