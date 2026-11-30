import React from 'react';
import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import ReceiptPreviewPaper from '../components/receipt/ReceiptPreviewPaper';
import { generateReceiptHtml } from '../utils/receiptHtmlGenerator';

const items = [{ name: 'A', price: 10, quantity: 1, vat: 21 }];
const base = { receiptNumber: '2026-0001', timestamp: '2026-11-30T10:00:00Z', paymentMethod: 'card', totalAmount: 10 };
const store = { storeName: 'S', eetEnabled: true };
const unsent = { ...base, pkp: 'A'.repeat(64), bkp: '11111111-22222222-33333333-44444444-55555555', eet_status: 'OFFLINE_PENDING' };
const sent = { ...base, fik: 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee', bkp: '11111111-22222222-33333333-44444444-55555555' };

const preview = (saleData) => render(
  <ReceiptPreviewPaper saleData={saleData} storeConfig={store} resolvedItems={items} is58mm={false} />
).container.textContent;
const html = (saleData) => generateReceiptHtml({ saleData, items, storeConfig: store, paperWidth: '80' });

describe('EET block of the receipt (audit M4)', () => {
  it.each([['preview', preview], ['HTML', html]])('%s: an unsent sale says it is waiting and keeps PKP', (_n, render_) => {
    const text = render_(unsent);
    expect(text).toContain('EET: čeká na odeslání');
    expect(text).toContain('PKP:');
    expect(text).toContain('BKP:');
    expect(text).not.toContain('neonline');
    expect(text).not.toContain('režim');
  });

  it.each([['preview', preview], ['HTML', html]])('%s: a sent sale prints a plain EET 2.0 title', (_n, render_) => {
    const text = render_(sent);
    expect(text).toContain('EET 2.0');
    expect(text).toContain('FIK:');
    expect(text).not.toContain('režim');
    expect(text).not.toContain('čeká na odeslání');
  });
});
