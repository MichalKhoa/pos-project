import React from 'react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import App from '../App';
import ErrorBoundary from '../components/ErrorBoundary';
import { LanguageProvider } from '../i18n/LanguageContext';
import { StoreConfigProvider, useStoreConfig } from '../context/StoreConfigContext';
import { ConfirmProvider } from '../context/ConfirmContext';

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
    createSaleBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS', receipt_number: '2026-000001' }),
    openCashDrawerBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    printReceiptBackend: vi.fn().mockResolvedValue({ status: 'PRINTED', physical: true }),
    fetchPrinterDevices: vi.fn().mockResolvedValue([]),
    fetchTerminalConfig: vi.fn().mockResolvedValue({ enabled: false }),
    fetchLitestreamStatus: vi.fn().mockResolvedValue(null),
    fetchLitestreamStatusBackend: vi.fn().mockResolvedValue(null)
  };
});

function AdminOn() {
  const { enterAdminMode } = useStoreConfig();
  return <button type="button" data-testid="admin-on" onClick={() => enterAdminMode('1234')} />;
}

const sale = (id, extra = {}) => ({
  id, receiptNumber: `2026-0000${id.slice(-1)}`, timestamp: new Date().toISOString(),
  totalAmount: 50, items: [{ id: 'a', name: 'X', price: 50, quantity: 1, vat: 21 }], paymentMethod: 'cash', ...extra
});

async function openDeleteDialog(sales) {
  localStorage.setItem('voltflow_pos_sales', JSON.stringify(sales));
  render(
    <ErrorBoundary>
      <LanguageProvider>
        <StoreConfigProvider>
          <ConfirmProvider>
            <App />
            <AdminOn />
          </ConfirmProvider>
        </StoreConfigProvider>
      </LanguageProvider>
    </ErrorBoundary>
  );
  fireEvent.click(await screen.findByTestId('admin-on'));
  window.location.hash = '';
  fireEvent.click(await screen.findByRole('button', { name: /Historie|Lịch sử|History/i }));
  const del = await screen.findAllByTitle(/test|thử/i);
  fireEvent.click(del.find(el => el.classList.contains('delete-item-btn')));
  return screen.findByRole('alertdialog');
}

describe('delete warnings for unsent sales', () => {
  beforeEach(() => { window.location.hash = ''; localStorage.clear(); });

  it('an unsent sale gets the strong loss warning', async () => {
    const dialog = await openDeleteDialog([sale('sale-1')]);
    expect(dialog.textContent).toContain('není uložený na serveru');
  });

  it('a stored sale gets the plain test-sale text', async () => {
    const dialog = await openDeleteDialog([sale('sale-2', { syncState: 'SYNCED' })]);
    expect(dialog.textContent).not.toContain('není uložený na serveru');
    expect(dialog.textContent).toContain('testovací prodej');
  });
});
