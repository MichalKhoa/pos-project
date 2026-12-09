# #0025 After cash sale the change to return vanishes: success banner shows total (not change) and auto-closes after 2.2 s

- 2026-12-09T20:52:11Z `issue`: After cash sale the change to return vanishes: success banner shows total (not change) and auto-closes after 2.2 s [src/components/CheckoutFlashBanner.jsx:13]
- 2026-12-09T21:00:42Z `fix`: App keeps lastChange after a cash sale. CheckoutFlashBanner shows a large change card with no timer; tap, next cart item or tab switch clears it, and it is hidden while a .modal-overlay is open. Tests in checkout_flash_banner.test.jsx; checked in browser. [src/components/CheckoutFlashBanner.jsx]
