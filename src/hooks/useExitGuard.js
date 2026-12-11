import { useCallback, useEffect, useRef } from 'react';

/**
 * Warns before the desktop app closes while sales are unsent (not stored on the server).
 * Window X: the close is cancelled and `onNeedConfirm` opens the shutdown modal.
 * Tray "Exit": the shell sends `request-exit`; with unsent sales the modal opens, else the app exits.
 * `confirmShutdown()` is called by the modal after the cashier confirmed; it lets the close through
 * and ends the app, whichever way the modal was opened (window X, tray Exit or the Shutdown button).
 * Outside Tauri this does nothing (the browser `beforeunload` in App covers it).
 */
export function useExitGuard({ unsentCount, onNeedConfirm }) {
  const countRef = useRef(unsentCount);
  const needConfirmRef = useRef(onNeedConfirm);
  const confirmedRef = useRef(false);

  useEffect(() => {
    countRef.current = unsentCount;
    needConfirmRef.current = onNeedConfirm;
  }, [unsentCount, onNeedConfirm]);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.__TAURI_INTERNALS__) return undefined;
    let disposed = false;
    const unlisten = [];
    const keep = (fn) => { if (disposed) fn(); else unlisten.push(fn); };

    (async () => {
      try {
        const { getCurrentWindow } = await import('@tauri-apps/api/window');
        const { listen } = await import('@tauri-apps/api/event');
        const { invoke } = await import('@tauri-apps/api/core');

        keep(await getCurrentWindow().onCloseRequested((event) => {
          if (countRef.current > 0 && !confirmedRef.current) {
            event.preventDefault();
            needConfirmRef.current?.();
          }
        }));

        keep(await listen('request-exit', async () => {
          await invoke('ack_exit_request').catch(() => {});
          if (countRef.current > 0 && !confirmedRef.current) {
            needConfirmRef.current?.();
          } else {
            invoke('exit_app').catch(() => {});
          }
        }));
      } catch (err) {
        console.warn('Exit guard unavailable:', err);
      }
    })();

    return () => {
      disposed = true;
      unlisten.forEach(fn => fn());
    };
  }, []);

  const confirmShutdown = useCallback(() => {
    confirmedRef.current = true;
    if (typeof window !== 'undefined' && window.__TAURI_INTERNALS__) {
      // window.close() does nothing in a Tauri webview: end the app from the shell.
      // Give the backend shutdown request time to leave first.
      setTimeout(async () => {
        const { invoke } = await import('@tauri-apps/api/core');
        invoke('exit_app').catch(() => {});
      }, 700);
    }
  }, []);

  return { confirmShutdown };
}
