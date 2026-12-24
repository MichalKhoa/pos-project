import React from 'react';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import App from '../App';
import ErrorBoundary from '../components/ErrorBoundary';
import { LanguageProvider } from '../i18n/LanguageContext';
import { StoreConfigProvider } from '../context/StoreConfigContext';

vi.mock('../api/posApi', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    fetchBackendRoot: vi.fn().mockResolvedValue({ online: true }),
    fetchEetStatus: vi.fn().mockResolvedValue(null),
    processEetQueue: vi.fn().mockResolvedValue({}),
    fetchSalesHistoryBackend: vi.fn().mockResolvedValue([]),
    normalizeSale: vi.fn(s => s),
    updateSaleRefundStatusBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    fetchCategoriesBackend: vi.fn().mockResolvedValue([]),
    saveCategoryBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    deleteCategoryBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    fetchPresetsBackend: vi.fn().mockResolvedValue([]),
    savePresetBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    deletePresetBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    reorderPresetsBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    fetchStoreConfigBackend: vi.fn().mockResolvedValue({}),
    saveStoreConfigBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    broadcastCustomerDisplay: vi.fn(),
    deleteSaleBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    purgeAllSalesBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    getCurrentShift: vi.fn().mockResolvedValue({ receipts_count: 0, total_revenue: 0, total_cash_sales: 0, card_sales: 0 }),
    createSaleBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS', receipt_number: '2027-0000001' }),
    openCashDrawerBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    printReceiptBackend: vi.fn().mockResolvedValue({ status: 'PRINTED', physical: true }),
    fetchPrinterDevices: vi.fn().mockResolvedValue([]),
    fetchTerminalConfig: vi.fn().mockResolvedValue({ enabled: false }),
    fetchLitestreamStatus: vi.fn().mockResolvedValue(null),
    fetchLitestreamStatusBackend: vi.fn().mockResolvedValue(null)
  };
});

describe('receipt numbering year rollover', () => {
  beforeEach(async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2027-01-01T09:00:00Z'));
    window.location.hash = '';
    localStorage.clear();
    localStorage.setItem('voltflow_pos_last_receipt_seq', '1500');
    localStorage.setItem('voltflow_pos_last_receipt_seq_2026', '1500');
    const posApi = await import('../api/posApi');
    posApi.createSaleBackend.mockClear();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('resets sequence to 0000001 (7 digits) in a new year despite prior year counter', async () => {
    const posApi = await import('../api/posApi');
    render(
      <ErrorBoundary>
        <LanguageProvider>
          <StoreConfigProvider>
            <App />
          </StoreConfigProvider>
        </LanguageProvider>
      </ErrorBoundary>
    );

    fireEvent.click(await screen.findByRole('button', { name: /Vlastní položka/i }));
    fireEvent.click(await screen.findByRole('button', { name: '1' }));
    fireEvent.click(screen.getByRole('button', { name: '5' }));
    fireEvent.click(screen.getByRole('button', { name: '0' }));
    fireEvent.click(screen.getByRole('button', { name: /Přidat do Košíku|Vložit do košíku/i }));
    fireEvent.click(screen.getByRole('button', { name: /^Hotovost$/i }));
    fireEvent.click(await screen.findByRole('button', { name: /Dokončit a vytisknout/i }));

    await waitFor(() => {
      expect(posApi.createSaleBackend).toHaveBeenCalledTimes(1);
    });
    expect(posApi.createSaleBackend.mock.calls[0][0].receiptNumber).toBe('2027-0000001');
    expect(localStorage.getItem('voltflow_pos_last_receipt_seq_2027')).toBe('1');
    expect(localStorage.getItem('voltflow_pos_last_receipt_seq_2026')).toBe('1500');
  });
});
