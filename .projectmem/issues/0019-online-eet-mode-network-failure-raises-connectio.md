# #0019 Online EET mode: network failure raises ConnectionError out of create_sale, so it returns HTTP 500 and the sale is not saved (audit H1)

- 2026-11-29T22:04:05Z `issue`: Online EET mode: network failure raises ConnectionError out of create_sale, so it returns HTTP 500 and the sale is not saved (audit H1) [backend/routers/sales.py:978]
- 2026-11-29T22:57:00Z `attempt`: Phase 1 removes the ConnectionError raise in send_sale_to_eet; create_sale still has no try (Phase 2 wraps it so any exception becomes OFFLINE_PENDING). [backend/services/eet_soap.py:290] (partial)
