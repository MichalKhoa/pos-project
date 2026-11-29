# #0020 EET daemon retries permanent rejections forever; 3 rejected oldest sales block the queue; no lock against /process-queue or /force-resend (audit H2, H3)

- 2026-11-29T22:04:08Z `issue`: EET daemon retries permanent rejections forever; 3 rejected oldest sales block the queue; no lock against /process-queue or /force-resend (audit H2, H3) [backend/services/eet_resend_daemon.py:24]
- 2026-11-29T23:37:51Z `attempt`: normalizeSale drops fik/pok/fikCode/fik_code when eet_status is OFFLINE_PENDING or ERROR, so fake FIKs that older builds left in localStorage never reach receipts or the CSV export. Test: src/__tests__/normalize_sale_fik.test.js. [src/api/posApi.js:232] (worked)
