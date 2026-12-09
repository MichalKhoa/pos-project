import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { LanguageProvider } from '../i18n/LanguageContext.jsx';
import { StoreConfigProvider } from '../context/StoreConfigContext.jsx';
import { ConfirmProvider } from '../context/ConfirmContext.jsx';
import PresetModal from '../components/PresetModal.jsx';
import QuickPresetGrid from '../components/QuickPresetGrid.jsx';
import SalesHistoryView from '../components/SalesHistoryView.jsx';
import { asPieceUnlessWeighted } from '../utils/weightedItems.js';

vi.mock('../api/posApi', async (importOriginal) => ({
  ...(await importOriginal()),
  fetchSalesHistoryBackend: vi.fn().mockResolvedValue([]),
  openSystemKeyboard: vi.fn().mockResolvedValue({ status: 'SUCCESS' })
}));

const wrap = (ui) => (
  <LanguageProvider>
    <StoreConfigProvider>
      <ConfirmProvider>{ui}</ConfirmProvider>
    </StoreConfigProvider>
  </LanguageProvider>
);

const presetModal = (storeConfig) => (
  <PresetModal
    isOpen={true}
    mode="add"
    categories={[{ id: 'all', name: 'Vše' }]}
    onClose={vi.fn()}
    onSave={vi.fn()}
    storeConfig={storeConfig}
  />
);

const history = (storeConfig) => (
  <SalesHistoryView
    salesHistory={[]}
    storeConfig={storeConfig}
    isAdminMode={false}
    onToggleAdminMode={() => {}}
    onDeleteSale={() => {}}
    onClearAllTestSales={() => {}}
    onInitiateRefund={() => {}}
  />
);

describe('Optional feature switches', () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('lang', 'cs');
  });

  it('SalesHistoryView shows the POHODA button only when pohodaExportEnabled is on', () => {
    const { rerender } = render(wrap(history({ pohodaExportEnabled: false })));
    expect(screen.queryByTitle(/POHODA XML/i)).toBeNull();
    rerender(wrap(history({ pohodaExportEnabled: true })));
    expect(screen.getByTitle(/POHODA XML/i)).toBeInTheDocument();
  });

  it('PresetModal shows units and the weighted switch only when weightedItemsEnabled is on', () => {
    const { rerender } = render(wrap(presetModal({ weightedItemsEnabled: false })));
    expect(screen.queryByText(/kg \(kilogramy\)/i)).toBeNull();
    expect(screen.queryByText(/Váhové zboží/i)).toBeNull();
    rerender(wrap(presetModal({ weightedItemsEnabled: true })));
    expect(screen.getByText(/kg \(kilogramy\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Váhové zboží/i)).toBeInTheDocument();
  });

  it('asPieceUnlessWeighted turns kg/g presets into pieces only when the switch is off', () => {
    const kg = { id: 'a', unit: 'kg', isWeighted: true };
    expect(asPieceUnlessWeighted(kg, false)).toEqual({ id: 'a', unit: 'ks', isWeighted: false, is_weighted: false });
    expect(asPieceUnlessWeighted(kg, true)).toBe(kg);
    const pcs = { id: 'b', unit: 'ks' };
    expect(asPieceUnlessWeighted(pcs, false)).toBe(pcs);
    expect(asPieceUnlessWeighted(undefined, false)).toBeUndefined();
  });

  it('PresetModal saves an existing kg preset as pieces when weightedItemsEnabled is off', () => {
    const onSave = vi.fn();
    render(wrap(
      <PresetModal
        isOpen={true}
        mode="edit"
        preset={{ id: 'w1', name: 'Jablka', price: 30, vat: 12, category: 'all', unit: 'kg', isWeighted: true }}
        categories={[{ id: 'all', name: 'Vše' }]}
        onClose={vi.fn()}
        onSave={onSave}
        storeConfig={{ weightedItemsEnabled: false }}
      />
    ));
    fireEvent.submit(document.getElementById('preset-form'));
    expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ unit: 'ks', isWeighted: false, is_weighted: false }));
  });

  it('QuickPresetGrid adds a weighted preset as a piece when weightedItemsEnabled is off', () => {
    const onAddToCart = vi.fn();
    const onOpenWeightModal = vi.fn();
    const presets = [{ id: 'w1', name: 'Jablka', price: 30, vat: 12, category: 'all', isWeighted: true, unit: 'kg' }];
    const grid = (storeConfig) => wrap(
      <QuickPresetGrid
        presets={presets}
        onAddToCart={onAddToCart}
        itemMultiplier={1}
        setItemMultiplier={() => {}}
        keypadAmount=""
        onClearKeypadAmount={() => {}}
        onOpenCustomModal={() => {}}
        onOpenWeightModal={onOpenWeightModal}
        storeConfig={storeConfig}
      />
    );

    const { rerender } = render(grid({ weightedItemsEnabled: false }));
    fireEvent.click(screen.getByText('Jablka'));
    expect(onOpenWeightModal).not.toHaveBeenCalled();
    expect(onAddToCart).toHaveBeenCalledTimes(1);
    expect(onAddToCart).toHaveBeenCalledWith(expect.objectContaining({ unit: 'ks', isWeighted: false, is_weighted: false }));

    rerender(grid({ weightedItemsEnabled: true }));
    fireEvent.click(screen.getByText('Jablka'));
    expect(onOpenWeightModal).toHaveBeenCalledTimes(1);
    expect(onAddToCart).toHaveBeenCalledTimes(1);
  });
});
