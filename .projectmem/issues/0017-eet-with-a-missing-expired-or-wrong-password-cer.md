# #0017 EET with a missing, expired or wrong-password cert sends unsigned SOAP and prints dummy PKP/BKP; no cert DIC or playground-cert checks (audit C2)

- 2026-11-29T22:04:00Z `issue`: EET with a missing, expired or wrong-password cert sends unsigned SOAP and prints dummy PKP/BKP; no cert DIC or playground-cert checks (audit C2) [backend/services/eet_crypto.py:112]
- 2026-11-29T22:56:59Z `attempt`: Phase 1: EETCryptoManager.certificate_problem (no key, non-RSA, expired, not yet valid, CN != DIC, playground in production) gates sign_and_submit_sale and verify; compute_pkp_and_bkp raises without key (dummy codes removed). Tests in test_eet_safety.py pass. [backend/services/eet_crypto.py:66] (worked)
