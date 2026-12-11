# #0027 run_wal_checkpoint never imported in backend/main.py: NameError every 15 min and silently at shutdown (59 hits in pos_backend.log)

- 2026-12-11T22:48:13Z `issue`: run_wal_checkpoint never imported in backend/main.py: NameError every 15 min and silently at shutdown (59 hits in pos_backend.log) [backend/main.py:108]
- 2026-12-11T23:07:39Z `fix`: Imported run_wal_checkpoint in main.py; test_wal_checkpoint_wiring fails without it and passes with it; backend 577 tests OK [backend/main.py:26]
