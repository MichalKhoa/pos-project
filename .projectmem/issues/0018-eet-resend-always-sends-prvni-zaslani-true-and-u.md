# #0018 EET resend always sends prvni_zaslani=true and uses exact total_amount, but the first send used the cash-rounded client total (audit C3)

- 2026-11-29T22:04:03Z `issue`: EET resend always sends prvni_zaslani=true and uses exact total_amount, but the first send used the cash-rounded client total (audit C3) [backend/services/eet_service.py:81]
- 2026-11-29T23:28:47Z `attempt`: create_sale, daemon, /process-queue and shutdown flush all send eet_amount(total, cash_rounding) and the stored timestamp; prvni_zaslani from eet_retry_count (CERT: refusals not counted). Tests: test_eet_resend.py (6), 428 backend OK. [backend/services/eet_resend_daemon.py:62] (worked)
- 2026-11-29T23:34:19Z `fix`: C3 fixed (Phase 3, ed7a29b). A resend rebuilds the body with eet_amount and eet_dat_trzby, and prvni_zaslani comes from eet_retry_count. Test: test_eet_resend. [backend/services/eet_resend_daemon.py:55]
