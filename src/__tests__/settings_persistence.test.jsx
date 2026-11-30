import React from 'react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { StoreConfigProvider, useStoreConfig } from '../context/StoreConfigContext';
import { LanguageProvider } from '../i18n/LanguageContext';
import { ConfirmProvider } from '../context/ConfirmContext';
import SettingsView from '../components/SettingsView';
import * as posApi from '../api/posApi';

vi.mock('../api/posApi', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    fetchBackendRoot: vi.fn().mockResolvedValue({ online: false }),
    fetchStoreConfigBackend: vi.fn().mockResolvedValue({}),
    saveStoreConfigBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    fetchPrinterDevices: vi.fn().mockResolvedValue([])
  };
});

beforeEach(() => {
  localStorage.clear();
  vi.clearAllMocks();
});

describe('settings persistence', () => {
  it('retries the config load while the backend answers null on cold start', async () => {
    posApi.fetchStoreConfigBackend
      .mockResolvedValueOnce(null)
      .mockResolvedValueOnce({ storeName: 'Real Shop' });
    function Probe() {
      const { storeConfig } = useStoreConfig();
      return <span>name:{storeConfig.storeName}</span>;
    }
    render(<StoreConfigProvider><Probe /></StoreConfigProvider>);
    await waitFor(() => expect(screen.getByText('name:Real Shop')).toBeInTheDocument(), { timeout: 2000 });
  });

  it('context saves send only the changed fields', async () => {
    function Probe() {
      const { setFontSize } = useStoreConfig();
      return <button onClick={() => setFontSize('xl')}>go</button>;
    }
    render(<StoreConfigProvider><Probe /></StoreConfigProvider>);
    fireEvent.click(screen.getByText('go'));
    await waitFor(() => expect(posApi.saveStoreConfigBackend).toHaveBeenCalledWith({ fontSize: 'xl' }));
  });

  const renderSettingsView = (onSave) => {
    const props = {
      onSaveStoreConfig: onSave,
      presets: [],
      onResetData: () => {},
      onNavigateToPresets: () => {},
      isAdminMode: true
    };
    const ui = (storeConfig) => (
      <LanguageProvider>
        <ConfirmProvider>
          <StoreConfigProvider>
            <SettingsView storeConfig={storeConfig} {...props} />
          </StoreConfigProvider>
        </ConfirmProvider>
      </LanguageProvider>
    );
    const { rerender } = render(ui({ storeName: 'Default', city: 'Default City' }));
    return (storeConfig) => rerender(ui(storeConfig));
  };

  it('a settings field save sends only that field, not the stale form copy', async () => {
    const onSave = vi.fn();
    const update = renderSettingsView(onSave);
    // Opened with defaults, then the real config arrives.
    update({ storeName: 'Real Shop', city: 'Brno' });

    const input = await screen.findByDisplayValue('Real Shop');
    fireEvent.change(input, { target: { value: 'Renamed' } });
    fireEvent.blur(input);

    expect(onSave).toHaveBeenCalledWith({ storeName: 'Renamed' });
  });

  it('keeps a field the user is still typing when the store config changes', async () => {
    const update = renderSettingsView(vi.fn());
    const input = await screen.findByDisplayValue('Default');
    fireEvent.change(input, { target: { value: 'Half typed' } });
    update({ storeName: 'Default', city: 'Brno' });
    expect(screen.getByDisplayValue('Half typed')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Brno')).toBeInTheDocument();
  });

  it('tells the user when a save fails', async () => {
    const update = renderSettingsView(vi.fn().mockResolvedValue({ status: 'ERROR' }));
    update({ storeName: 'Real Shop' });
    const input = await screen.findByDisplayValue('Real Shop');
    fireEvent.change(input, { target: { value: 'Renamed' } });
    fireEvent.blur(input);
    expect(await screen.findByText(/nepodařilo uložit\. Zkontrolujte|Could not save the setting/)).toBeInTheDocument();
  });

  it('keeps retrying the config load past the old 15 s limit', async () => {
    vi.useFakeTimers();
    try {
      posApi.fetchStoreConfigBackend.mockResolvedValue(null);
      function Probe() {
        const { storeConfig } = useStoreConfig();
        return <span>name:{storeConfig.storeName}</span>;
      }
      render(<StoreConfigProvider><Probe /></StoreConfigProvider>);
      await vi.advanceTimersByTimeAsync(60000);
      posApi.fetchStoreConfigBackend.mockResolvedValue({ storeName: 'Late Shop' });
      await vi.advanceTimersByTimeAsync(5000);
      expect(screen.getByText('name:Late Shop')).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it('a JSON import never overwrites the payment terminal or the EET register identity', async () => {
    const onSave = vi.fn().mockResolvedValue({ status: 'SUCCESS' });
    renderSettingsView(onSave);
    fireEvent.click(screen.getByText('Zálohy & Systém'));
    const input = document.querySelector('input[type="file"][accept=".json"]');
    const backup = {
      storeConfig: {
        storeName: 'Imported Shop',
        csobTerminalEnabled: true, csobTerminalIp: '10.0.0.9', csobTerminalPort: 9999, csobTerminalId: 'OLD',
        eetEnabled: true, eetEnvironment: 'production', idProvozovny: '99', idPokl: '7'
      }
    };
    const file = new File([JSON.stringify(backup)], 'backup.json', { type: 'application/json' });
    fireEvent.change(input, { target: { files: [file] } });
    await waitFor(() => expect(onSave).toHaveBeenCalledWith({ storeName: 'Imported Shop' }));
  });
});
