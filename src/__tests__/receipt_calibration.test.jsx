import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent } from '@testing-library/react';
import { LanguageProvider } from '../i18n/LanguageContext';
import ReceiptSection from '../components/settings/ReceiptSection';
import ReceiptPreviewPaper from '../components/receipt/ReceiptPreviewPaper';
import { receiptLineDots, receiptSeparatorDots } from '../utils/receiptCalibration';

const sale = { receiptNumber: '2026-0001', timestamp: '2026-12-09T10:00:00', totalAmount: 10, paymentMethod: 'card' };
const items = [{ id: '1', name: 'Rohlik', price: 10, quantity: 1, vat: 12 }];
const paper = (config) => render(
  <ReceiptPreviewPaper saleData={sale} storeConfig={config} resolvedItems={items} />
).container.querySelector('.receipt-paper');

describe('receipt calibration', () => {
  it('picks the line pitch of the receipt font and clamps it', () => {
    expect(receiptLineDots({})).toMatchObject({ key: 'receiptLineDotsB', dots: 21 });
    expect(receiptLineDots({ receiptFontSize: 'standard', receiptLineDotsA: 99 })).toMatchObject({ key: 'receiptLineDotsA', dots: 60 });
  });

  it('uses the preset until separator dots are saved', () => {
    expect(receiptSeparatorDots({ receiptSeparatorSpacing: 'spacious' })).toBe(16);
    expect(receiptSeparatorDots({ receiptSeparatorSpacing: 'spacious', receiptSeparatorDots: 30 })).toBe(30);
  });

  it('keeps the default preview and scales line height with the pitch', () => {
    expect(paper({}).style.lineHeight).toBe('1.2');
    expect(paper({ receiptLineDotsB: 42 }).style.lineHeight).toBe('2.4');
  });
});

describe('receipt calibration sliders', () => {
  it('previews while dragging and saves once on release', () => {
    const save = vi.fn();
    const setConfig = vi.fn();
    const { container } = render(
      <LanguageProvider>
        <ReceiptSection config={{}} setConfig={setConfig} saveConfigBatch={save} />
      </LanguageProvider>
    );
    const slider = container.querySelector('#receipt-line-dots');
    fireEvent.change(slider, { target: { value: '30' } });
    fireEvent.change(slider, { target: { value: '33' } });
    expect(save).not.toHaveBeenCalled();
    expect(setConfig).toHaveBeenCalledTimes(2);
    fireEvent.pointerUp(slider);
    fireEvent.blur(slider);
    expect(save).toHaveBeenCalledTimes(1);
    expect(save).toHaveBeenCalledWith({ receiptLineDotsB: 33 });
  });
});
