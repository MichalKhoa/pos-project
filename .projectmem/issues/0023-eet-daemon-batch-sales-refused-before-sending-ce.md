# #0023 EET daemon batch: sales refused before sending (CERT:/CONFIG:) stay OFFLINE_PENDING among the 20 oldest, so 20+ refused sales (e.g. old DIC after a cert change) starve newer sales and add 20 audit rows per cycle. From Phase 1 review of Phase 2.

- 2026-11-30T17:39:42Z `issue`: EET daemon batch: sales refused before sending (CERT:/CONFIG:) stay OFFLINE_PENDING among the 20 oldest, so 20+ refused sales (e.g. old DIC after a cert change) starve newer sales and add 20 audit rows per cycle. From Phase 1 review of Phase 2. [backend/services/eet_resend_daemon.py:40]
