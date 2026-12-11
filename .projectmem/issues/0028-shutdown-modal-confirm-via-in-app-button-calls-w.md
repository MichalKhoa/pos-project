# #0028 Shutdown modal confirm via in-app button calls window.close() (no-op in Tauri); exit_app only invoked on tray path, so window stays after backend os._exit

- 2026-12-11T22:48:14Z `issue`: Shutdown modal confirm via in-app button calls window.close() (no-op in Tauri); exit_app only invoked on tray path, so window stays after backend os._exit [src/components/ShutdownModal.jsx:20]
- 2026-12-11T23:07:41Z `fix`: confirmShutdown always invokes exit_app in Tauri; Rust on_window_event exits app and sidecar when main window is destroyed; exit_guard test added, 760 frontend tests OK, cargo check OK [src/hooks/useExitGuard.js:59]
