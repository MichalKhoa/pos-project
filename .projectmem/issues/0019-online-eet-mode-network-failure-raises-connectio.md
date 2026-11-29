# #0019 Online EET mode: network failure raises ConnectionError out of create_sale, so it returns HTTP 500 and the sale is not saved (audit H1)

- 2026-11-29T22:04:05Z `issue`: Online EET mode: network failure raises ConnectionError out of create_sale, so it returns HTTP 500 and the sale is not saved (audit H1) [backend/routers/sales.py:978]
- 2026-11-29T22:57:00Z `attempt`: Phase 1 removes the ConnectionError raise in send_sale_to_eet; create_sale still has no try (Phase 2 wraps it so any exception becomes OFFLINE_PENDING). [backend/services/eet_soap.py:290] (partial)
- 2026-11-29T23:01:05Z `attempt`: create_sale wraps sign_and_submit_sale in try/except: any exception saves the sale as OFFLINE_PENDING with no codes; is_sent_to_eet only for EVD_OK. Tests: backend/tests/test_eet_sale_save.py (5), suite 422 OK. [backend/routers/sales.py:977] (worked)
- 2026-11-29T23:34:22Z `fix`: H1 fixed (Phase 2, b4990cc). The SOAP client never raises, and create_sale always saves the sale as OFFLINE_PENDING. Test: test_eet_sale_save. [backend/routers/sales.py:978]
