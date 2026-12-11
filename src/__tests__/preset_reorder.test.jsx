import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, createEvent, waitFor } from '@testing-library/react';
import QuickPresetGrid from '../components/QuickPresetGrid';
import { LanguageProvider } from '../i18n/LanguageContext';
import { ConfirmProvider } from '../context/ConfirmContext.jsx';

vi.mock('../api/posApi', () => ({ openSystemKeyboard: vi.fn().mockResolvedValue({ status: 'SUCCESS' }) }));

const presets = [
  { id: 'a', name: 'Alfa', price: 10, vat: 21, category: 'all' },
  { id: 'b', name: 'Beta', price: 20, vat: 21, category: 'all' },
  { id: 'c', name: 'Gama', price: 30, vat: 21, category: 'all' }
];

describe('preset tile reordering', () => {
  it('dragging a tile onto another in edit mode reorders them', () => {
    const onReorderPresets = vi.fn();
    render(
      <LanguageProvider>
        <QuickPresetGrid presets={presets} onAddToCart={() => {}} onReorderPresets={onReorderPresets} />
      </LanguageProvider>
    );
    fireEvent.click(screen.getByRole('button', { name: 'Upravit' }));
    const tiles = document.querySelectorAll('.preset-card');
    const dataTransfer = { setData: () => {}, effectAllowed: '', dropEffect: '' };

    fireEvent.dragStart(tiles[0], { dataTransfer });
    const over = createEvent.dragOver(tiles[2], { dataTransfer });
    fireEvent(tiles[2], over);
    expect(over.defaultPrevented).toBe(true); // tile accepts the drop
    fireEvent.drop(tiles[2], { dataTransfer });

    expect(onReorderPresets).toHaveBeenCalledTimes(1);
    expect(onReorderPresets.mock.calls[0][0].map((p) => p.id)).toEqual(['b', 'c', 'a']);
  });

  it('dragging a tile onto the trash zone asks, then deletes it', async () => {
    const onDeletePreset = vi.fn();
    render(
      <LanguageProvider>
        <ConfirmProvider>
          <QuickPresetGrid presets={presets} onAddToCart={() => {}} onDeletePreset={onDeletePreset} />
        </ConfirmProvider>
      </LanguageProvider>
    );
    fireEvent.click(screen.getByRole('button', { name: 'Upravit' }));
    const tiles = document.querySelectorAll('.preset-card');
    const trash = document.querySelector('.preset-trash-dropzone');
    const dataTransfer = { setData: () => {}, effectAllowed: '', dropEffect: '' };

    fireEvent.dragStart(tiles[1], { dataTransfer });
    const over = createEvent.dragOver(trash, { dataTransfer });
    fireEvent(trash, over);
    expect(over.defaultPrevented).toBe(true);
    fireEvent.drop(trash, { dataTransfer });
    fireEvent.dragEnd(tiles[1], { dataTransfer });

    const dialog = await screen.findByRole('alertdialog');
    fireEvent.click(dialog.querySelector('button.danger, button[class*="danger"], .btn-danger') || [...dialog.querySelectorAll('button')].pop());
    await waitFor(() => expect(onDeletePreset).toHaveBeenCalledWith('b'));
  });
});
