import React from 'react';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { StoreConfigProvider } from '../context/StoreConfigContext';
import { LanguageProvider } from '../i18n/LanguageContext';
import { ConfirmProvider } from '../context/ConfirmContext';
import SettingsView from '../components/SettingsView';
import ReceiptPreviewPaper from '../components/receipt/ReceiptPreviewPaper';
import { generateReceiptHtml } from '../utils/receiptHtmlGenerator';
import * as posApi from '../api/posApi';

vi.mock('../api/posApi', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    fetchBackendRoot: vi.fn().mockResolvedValue({ online: false }),
    fetchStoreConfigBackend: vi.fn().mockResolvedValue({}),
    saveStoreConfigBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    fetchPrinterDevices: vi.fn().mockResolvedValue([]),
    fetchEetStatus: vi.fn().mockResolvedValue(null),
    fetchTerminalConfig: vi.fn().mockResolvedValue(null),
    fetchLitestreamStatus: vi.fn().mockResolvedValue(null)
  };
});

beforeEach(() => {
  localStorage.clear();
  vi.clearAllMocks();
});

const renderSettings = (onSave, storeConfig = {}) => render(
  <LanguageProvider>
    <ConfirmProvider>
      <StoreConfigProvider>
        <SettingsView
          storeConfig={storeConfig}
          onSaveStoreConfig={onSave}
          presets={[]}
          onResetData={() => {}}
          onNavigateToPresets={() => {}}
          isAdminMode
        />
      </StoreConfigProvider>
    </ConfirmProvider>
  </LanguageProvider>
);

describe('EET register identity in the React settings (audit M7)', () => {
  it('saves id_provozovny and id_pokl under the keys PUT /config accepts', async () => {
    const onSave = vi.fn().mockResolvedValue({ status: 'SUCCESS' });
    renderSettings(onSave, { idProvozovny: '', idPokl: '' });
    fireEvent.click(screen.getByText('Zálohy & Systém'));

    const prov = screen.getByLabelText(/id_provozovny/);
    fireEvent.change(prov, { target: { value: '22' } });
    fireEvent.blur(prov);
    const pokl = screen.getByLabelText(/id_pokl/);
    fireEvent.change(pokl, { target: { value: 'KASA-7' } });
    fireEvent.blur(pokl);

    expect(onSave).toHaveBeenCalledWith({ idProvozovny: '22' });
    expect(onSave).toHaveBeenCalledWith({ idPokl: 'KASA-7' });
  });

  it('shows the server message when a save is refused', async () => {
    const onSave = vi.fn().mockResolvedValue({ status: 'ERROR', detail: 'IČO má chybnou kontrolní číslici.' });
    renderSettings(onSave, { ico: '27082440' });
    const input = await screen.findByDisplayValue('27082440');
    fireEvent.change(input, { target: { value: '12345679' } });
    fireEvent.blur(input);
    expect(await screen.findByText('IČO má chybnou kontrolní číslici.')).toBeInTheDocument();
  });

  it('an empty DIČ stays empty in the form: /eet/status is not read for it', async () => {
    posApi.fetchBackendRoot.mockResolvedValueOnce({ online: true });
    posApi.fetchEetStatus.mockResolvedValueOnce({ dic: 'CZ00000019', id_provozovny: '11', id_pokl: '1' });
    renderSettings(vi.fn(), { ico: '27082440', dic: '' });
    await waitFor(() => expect(posApi.fetchEetStatus).toHaveBeenCalled());
    await screen.findByDisplayValue('27082440');
    expect(screen.queryByDisplayValue('CZ00000019')).toBeNull();
  });

  it('a JSON import drops the placeholder IČO and DIČ of older builds', async () => {
    const onSave = vi.fn().mockResolvedValue({ status: 'SUCCESS' });
    renderSettings(onSave);
    fireEvent.click(screen.getByText('Zálohy & Systém'));
    const input = document.querySelector('input[type="file"][accept=".json"]');
    const backup = { storeConfig: { storeName: 'Old Shop', ico: '12345678', dic: 'CZ12345678' } };
    fireEvent.change(input, { target: { files: [new File([JSON.stringify(backup)], 'b.json')] } });
    await waitFor(() => expect(onSave).toHaveBeenCalledWith({ storeName: 'Old Shop' }));
  });
});

describe('saveStoreConfigBackend on HTTP 422', () => {
  const realFetch = global.fetch;
  afterEach(() => { global.fetch = realFetch; });

  it('returns the field and message', async () => {
    const { saveStoreConfigBackend } = await vi.importActual('../api/posApi');
    global.fetch = vi.fn().mockResolvedValue({
      ok: false, status: 422,
      json: () => Promise.resolve({ detail: { field: 'dic', message: 'DIČ nepatří k zadanému IČO.' } })
    });
    const res = await saveStoreConfigBackend({ dic: 'CZ87654321' });
    expect(res).toMatchObject({ status: 'ERROR', field: 'dic', detail: 'DIČ nepatří k zadanému IČO.' });
  });
});

describe('receipt header (audit M7, decision 7)', () => {
  const saleData = { receiptNumber: '2026-0001', timestamp: '2026-11-30T10:00:00Z', paymentMethod: 'card', totalAmount: 10 };
  const items = [{ name: 'A', price: 10, quantity: 1, vat: 21 }];
  const withoutDic = { storeName: 'S', ico: '27082440', dic: '', idProvozovny: '11', idPokl: 'KASA-7', registerNo: 'Pokladna #01' };

  it('the HTML receipt prints id_pokl and no empty DIČ', () => {
    const html = generateReceiptHtml({ saleData, items, storeConfig: withoutDic, paperWidth: '80' });
    expect(html).toContain('IČO: 27082440 (Plátce DPH)');
    expect(html).not.toContain('DIČ:');
    expect(html).toContain('Provozovna: 11 | Pokladna: KASA-7');
    expect(html).not.toContain('Pokladna #01');
  });

  it('the HTML receipt prints no made-up IDs', () => {
    const html = generateReceiptHtml({ saleData, items, storeConfig: { storeName: 'S' }, paperWidth: '80' });
    expect(html).not.toContain('Provozovna');
    expect(html).not.toContain('IČO');
  });

  it('the preview prints id_pokl and no empty DIČ', () => {
    const { container } = render(
      <ReceiptPreviewPaper saleData={saleData} storeConfig={withoutDic} resolvedItems={items} is58mm={false} />
    );
    expect(container.textContent).toContain('IČO: 27082440 (Plátce DPH)');
    expect(container.textContent).not.toContain('DIČ:');
    expect(container.textContent).toContain('Provozovna: 11 | Pokladna: KASA-7');
    expect(container.textContent).not.toContain('Pokladna #01');
  });
});
