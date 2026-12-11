import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, act } from '@testing-library/react';
import ReceiptModal from '../components/ReceiptModal';
import { LanguageProvider } from '../i18n/LanguageContext';
import { DEFAULT_STORE_CONFIG } from '../data/initialData';

vi.mock('../api/posApi', async (importOriginal) => ({
  ...(await importOriginal()),
  printReceiptBackend: vi.fn().mockResolvedValue({ status: 'PRINTED' })
}));

const sale = {
  receiptNumber: '2026-0001',
  totalAmount: 350,
  paymentMethod: 'cash',
  timestamp: new Date().toISOString(),
  items: [{ id: '1', name: 'Tričko', price: 350, quantity: 1, vat: 21 }],
  taxSummary: { '21': { rate: 21, net: 289.26, tax: 60.74, gross: 350 } }
};

function setup(props = {}) {
  const onClose = vi.fn();
  const view = render(
    <LanguageProvider>
      <ReceiptModal saleData={sale} storeConfig={DEFAULT_STORE_CONFIG} onClose={onClose} onNewSale={() => {}} disableAutoPrint {...props} />
    </LanguageProvider>
  );
  return { onClose, overlay: view.container.querySelector('.modal-overlay') };
}

describe('ReceiptModal dismissal', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('closes on a click on the backdrop, not inside the card', () => {
    const { onClose, overlay } = setup();
    fireEvent.click(screen.getByText(/Tričko/));
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(overlay);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('stays open without autoCloseMs', () => {
    const { onClose } = setup();
    act(() => { vi.advanceTimersByTime(600000); });
    expect(onClose).not.toHaveBeenCalled();
  });

  it('closes after autoCloseMs', () => {
    const { onClose } = setup({ autoCloseMs: 1000 });
    act(() => { vi.advanceTimersByTime(999); });
    expect(onClose).not.toHaveBeenCalled();
    act(() => { vi.advanceTimersByTime(2); });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('a touch inside restarts the countdown', () => {
    const { onClose, overlay } = setup({ autoCloseMs: 1000 });
    act(() => { vi.advanceTimersByTime(800); });
    fireEvent.pointerDown(overlay);
    act(() => { vi.advanceTimersByTime(800); });
    expect(onClose).not.toHaveBeenCalled();
    act(() => { vi.advanceTimersByTime(300); });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
