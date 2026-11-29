# #0017 EET with a missing, expired or wrong-password cert sends unsigned SOAP and prints dummy PKP/BKP; no cert DIC or playground-cert checks (audit C2)

- 2026-11-29T22:04:00Z `issue`: EET with a missing, expired or wrong-password cert sends unsigned SOAP and prints dummy PKP/BKP; no cert DIC or playground-cert checks (audit C2) [backend/services/eet_crypto.py:112]
- 2026-11-29T22:56:59Z `attempt`: Phase 1: EETCryptoManager.certificate_problem (no key, non-RSA, expired, not yet valid, CN != DIC, playground in production) gates sign_and_submit_sale and verify; compute_pkp_and_bkp raises without key (dummy codes removed). Tests in test_eet_safety.py pass. [backend/services/eet_crypto.py:66] (worked)
- 2026-11-29T23:34:15Z `fix`: C2 fixed (Phase 1, 7bb0713). certificate_problem refuses to sign or send without a valid certificate that matches the DIC, in every environment. Test: test_eet_safety. [backend/services/eet_service.py:78]
