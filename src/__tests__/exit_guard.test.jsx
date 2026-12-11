import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, waitFor, act } from '@testing-library/react';

const handlers = {};
const invoke = vi.fn().mockResolvedValue(undefined);
vi.mock('@tauri-apps/api/core', () => ({ invoke: (...a) => invoke(...a) }));
vi.mock('@tauri-apps/api/window', () => ({
  getCurrentWindow: () => ({ onCloseRequested: async (cb) => { handlers.close = cb; return () => {}; } })
}));
vi.mock('@tauri-apps/api/event', () => ({
  listen: async (name, cb) => { handlers[name] = cb; return () => {}; }
}));

import { useExitGuard } from '../hooks/useExitGuard';

let api;
function Harness({ unsentCount, onNeedConfirm }) {
  api = useExitGuard({ unsentCount, onNeedConfirm });
  return null;
}

describe('useExitGuard (Tauri)', () => {
  beforeEach(() => {
    window.__TAURI_INTERNALS__ = {};
    invoke.mockClear();
    Object.keys(handlers).forEach(k => delete handlers[k]);
  });
  afterEach(() => { delete window.__TAURI_INTERNALS__; });

  const mount = async (unsentCount, onNeedConfirm = vi.fn()) => {
    render(<Harness unsentCount={unsentCount} onNeedConfirm={onNeedConfirm} />);
    await waitFor(() => expect(handlers['request-exit']).toBeTruthy());
    return onNeedConfirm;
  };

  it('window close with unsent sales is cancelled and asks the cashier', async () => {
    const need = await mount(2);
    const ev = { preventDefault: vi.fn() };
    handlers.close(ev);
    expect(ev.preventDefault).toHaveBeenCalled();
    expect(need).toHaveBeenCalled();
  });

  it('window close with nothing unsent goes through', async () => {
    const need = await mount(0);
    const ev = { preventDefault: vi.fn() };
    handlers.close(ev);
    expect(ev.preventDefault).not.toHaveBeenCalled();
    expect(need).not.toHaveBeenCalled();
  });

  it('after the cashier confirmed, the close goes through', async () => {
    await mount(2);
    act(() => api.confirmShutdown());
    const ev = { preventDefault: vi.fn() };
    handlers.close(ev);
    expect(ev.preventDefault).not.toHaveBeenCalled();
  });

  it('tray exit with unsent sales asks, acknowledges, and does not exit', async () => {
    const need = await mount(1);
    await act(async () => { await handlers['request-exit'](); });
    expect(invoke).toHaveBeenCalledWith('ack_exit_request');
    expect(invoke).not.toHaveBeenCalledWith('exit_app');
    expect(need).toHaveBeenCalled();
  });

  it('tray exit with nothing unsent exits at once', async () => {
    await mount(0);
    await act(async () => { await handlers['request-exit'](); });
    expect(invoke).toHaveBeenCalledWith('ack_exit_request');
    expect(invoke).toHaveBeenCalledWith('exit_app');
  });

  it('cancelling the modal after a tray exit stops a later shutdown from exiting the app', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await mount(1);
    await act(async () => { await handlers['request-exit'](); });
    act(() => api.cancelShutdown());
    act(() => api.confirmShutdown());
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    vi.useRealTimers();
    expect(invoke).not.toHaveBeenCalledWith('exit_app');
  });
});
