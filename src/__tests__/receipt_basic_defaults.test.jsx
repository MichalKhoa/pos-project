import React from 'react';
import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import ReceiptPreviewPaper from '../components/receipt/ReceiptPreviewPaper';
import { generateReceiptHtml } from '../utils/receiptHtmlGenerator';

// The receipt prints only the basics unless the owner turns the cashier name or POS branding on.
const sale = { receiptNumber: '2026-0001', timestamp: '2026-12-09T10:00:00', cashier: 'Jana', totalAmount: 10, paymentMethod: 'card' };
const items = [{ id: '1', name: 'Rohlik', price: 10, quantity: 1, vat: 12 }];

describe('receipt basics by default', () => {
  it('omits cashier and branding when the options are not set', () => {
    const html = generateReceiptHtml({ saleData: sale, items, storeConfig: {}, paperWidth: '80' });
    expect(html).not.toContain('Obsluha');
    expect(html).not.toContain('VoltFlow POS</');
    const { container } = render(<ReceiptPreviewPaper saleData={sale} storeConfig={{}} resolvedItems={items} />);
    expect(container.textContent).not.toContain('Jana');
    expect(container.textContent).not.toContain('Vystaveno v pokladním systému');
  });

  it('prints them when turned on', () => {
    const config = { receiptShowCashier: true, receiptShowBranding: true };
    const html = generateReceiptHtml({ saleData: sale, items, storeConfig: config, paperWidth: '80' });
    expect(html).toContain('Jana');
    const { container } = render(<ReceiptPreviewPaper saleData={sale} storeConfig={config} resolvedItems={items} />);
    expect(container.textContent).toContain('Jana');
    expect(container.textContent).toContain('Vystaveno v pokladním systému');
  });
});
