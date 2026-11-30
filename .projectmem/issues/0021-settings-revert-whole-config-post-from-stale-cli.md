# #0021 Settings revert: whole-config POST from stale client copy (cold start null fetch, SettingsView mount snapshot) overwrites DB with defaults/old values

- 2026-11-30T14:35:57Z `issue`: Settings revert: whole-config POST from stale client copy (cold start null fetch, SettingsView mount snapshot) overwrites DB with defaults/old values [src/components/SettingsView.jsx:327]
- 2026-11-30T16:09:39Z `fix`: Settings saves send only changed fields (SettingsView, Layout/BackupSection, context); App merges partial updates; context retries config load on null; SettingsView syncs from storeConfig but keeps unsaved edits; failed save shows config_save_failed. Test: settings_persistence.test.jsx (5 pass, fail on old code); 612 tests, lint, build green. [src/components/SettingsView.jsx:333]
