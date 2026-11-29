# #0016 EET offline fallback fabricates a '-ff' POK; create_sale stores it as fik_code and the receipt prints it as a real FIK (audit C1)

- 2026-11-29T22:03:58Z `issue`: EET offline fallback fabricates a '-ff' POK; create_sale stores it as fik_code and the receipt prints it as a real FIK (audit C1) [backend/services/eet_soap.py:296]
- 2026-11-29T22:56:55Z `attempt`: Phase 1: send_sale_to_eet returns OFFLINE_PENDING/VERIFIED with pok=None, never raises, refuses unsigned sends. Tests: backend/tests/test_eet_safety.py (25 pass), full backend suite 417 OK. Not committed. [backend/services/eet_soap.py:211] (worked)
- 2026-11-29T23:34:11Z `fix`: C1 fixed (Phase 1, 7bb0713). The Phase 4 migration clear_fabricated_fik nulls fik_code on OFFLINE_PENDING and ERROR sales. Tests: test_eet_safety, test_migrations.TestClearFabricatedFik. [backend/migrations.py:584]
