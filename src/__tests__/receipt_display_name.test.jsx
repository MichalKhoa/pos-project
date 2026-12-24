import React from 'react';
import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import ReceiptPreviewPaper from '../components/receipt/ReceiptPreviewPaper';
import { generateReceiptHtml } from '../utils/receiptHtmlGenerator';

const SALE = {
  receiptNumber: '2026-0000001',
  timestamp: '2026-12-24T09:00:00Z',
  items: [{ name: 'Chléb', price: 45, quantity: 1, vat: 12 }],
  totalAmount: 45,
  paymentMethod: 'cash'
};

describe('storeDisplayName on receipts', () => {
  it('shows display name in header and legal name small below address', () => {
    const config = {
      storeDisplayName: 'Potraviny U Rohu',
      storeName: 'Jan Novák',
      street: 'Hlavní 1',
      city: '110 00 Praha',
      ico: '27082440'
    };

    const { container } = render(<ReceiptPreviewPaper saleData={SALE} storeConfig={config} resolvedItems={SALE.items} />);
    expect(container.querySelector('.receipt-store-name').textContent).toBe('Potraviny U Rohu');
    expect(container.querySelector('.receipt-legal-name').textContent).toBe('Jan Novák');

    const html = generateReceiptHtml({ saleData: SALE, items: SALE.items, storeConfig: config });
    expect(html.indexOf('Potraviny U Rohu')).toBeGreaterThan(-1);
    expect(html.indexOf('Jan Novák')).toBeGreaterThan(html.indexOf('Potraviny U Rohu'));
    expect(html.indexOf('Jan Novák')).toBeLessThan(html.indexOf('27082440'));
  });

  it('keeps storeName in header without duplicate line when display name is blank', () => {
    const config = { storeDisplayName: '  ', storeName: 'Jan Novák' };
    const { container } = render(<ReceiptPreviewPaper saleData={SALE} storeConfig={config} resolvedItems={SALE.items} />);
    expect(container.querySelector('.receipt-store-name').textContent).toBe('Jan Novák');
    expect(container.querySelector('.receipt-legal-name')).toBeNull();

    const html = generateReceiptHtml({ saleData: SALE, items: SALE.items, storeConfig: config });
    expect(html.match(/Jan Novák/g)).toHaveLength(1);
  });
});
