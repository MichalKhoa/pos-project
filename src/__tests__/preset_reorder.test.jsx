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

describe('grouped category rows', () => {
  const categories = [
    { id: 'all', name: 'Všechny položky' },
    { id: 'drinks', name: 'Nápoje' },
    { id: 'bakery', name: 'Pečivo' },
    { id: 'empty', name: 'Prázdná' }
  ];
  const categorized = [
    { id: 'p1', name: 'Káva', price: 50, vat: 21, category: 'drinks' },
    { id: 'p2', name: 'Rohlík', price: 5, vat: 12, category: 'bakery' },
    { id: 'p3', name: 'Čaj', price: 40, vat: 21, category: 'drinks' },
    { id: 'p4', name: 'Taška', price: 3, vat: 21, category: 'all' }
  ];

  it('groups tiles into non-empty category sections in All view with trailing uncategorized section', () => {
    const { container } = render(
      <LanguageProvider>
        <QuickPresetGrid presets={categorized} categories={categories} onAddToCart={() => {}} />
      </LanguageProvider>
    );
    const sections = [...container.querySelectorAll('.preset-category-section')];
    expect(sections.map(s => s.getAttribute('data-category-section'))).toEqual(['drinks', 'bakery', '__other__']);
    expect(sections.map(s => s.querySelector('.preset-category-title').textContent)).toEqual(['Nápoje', 'Pečivo', 'Ostatní']);
    expect(sections.map(s => s.querySelector('.preset-category-count').textContent)).toEqual(['2', '1', '1']);
  });

  it('renders a flat grid when filtering a single category and groups again when searching', () => {
    const { container } = render(
      <LanguageProvider>
        <QuickPresetGrid presets={categorized} categories={categories} onAddToCart={() => {}} />
      </LanguageProvider>
    );
    fireEvent.click(screen.getByRole('button', { name: 'Nápoje' }));
    expect(container.querySelectorAll('.preset-category-section')).toHaveLength(0);
    expect([...container.querySelectorAll('.preset-name')].map(el => el.textContent)).toEqual(['Káva', 'Čaj']);

    fireEvent.change(container.querySelector('.preset-search-input'), { target: { value: 'Rohlík' } });
    const sections = [...container.querySelectorAll('.preset-category-section')];
    expect(sections.map(s => s.getAttribute('data-category-section'))).toEqual(['bakery']);
  });

  it('blocks cross-category drag reorder in grouped mode and allows reordering within a section', () => {
    const onReorderPresets = vi.fn();
    render(
      <LanguageProvider>
        <QuickPresetGrid presets={categorized} categories={categories} onAddToCart={() => {}} onReorderPresets={onReorderPresets} />
      </LanguageProvider>
    );
    fireEvent.click(screen.getByRole('button', { name: 'Upravit' }));
    const dataTransfer = { setData: () => {}, effectAllowed: '', dropEffect: '' };
    const drinkTiles = document.querySelectorAll('[data-category-section="drinks"] .preset-card');
    const bakeryTile = document.querySelector('[data-category-section="bakery"] .preset-card');

    fireEvent.dragStart(drinkTiles[0], { dataTransfer });
    const crossOver = createEvent.dragOver(bakeryTile, { dataTransfer });
    fireEvent(bakeryTile, crossOver);
    expect(crossOver.defaultPrevented).toBe(false);
    fireEvent.drop(bakeryTile, { dataTransfer });
    expect(onReorderPresets).not.toHaveBeenCalled();

    fireEvent.dragStart(drinkTiles[0], { dataTransfer });
    fireEvent.dragOver(drinkTiles[1], { dataTransfer });
    fireEvent.drop(drinkTiles[1], { dataTransfer });
    expect(onReorderPresets).toHaveBeenCalledTimes(1);
    const ids = onReorderPresets.mock.calls[0][0].map(p => p.id);
    expect(ids.indexOf('p3')).toBeLessThan(ids.indexOf('p1'));
  });

  it('switches to columns layout via storeConfig or localStorage without inline column override', () => {
    localStorage.setItem('pos_preset_category_layout', 'columns');
    try {
      const { container, rerender } = render(
        <LanguageProvider>
          <QuickPresetGrid
            presets={categorized}
            categories={categories}
            storeConfig={{ presetGridColumns: '5' }}
            onAddToCart={() => {}}
          />
        </LanguageProvider>
      );
      expect(container.querySelector('.preset-category-groups.is-columns')).not.toBeNull();
      expect(container.querySelector('.preset-category-section .preset-grid').style.gridTemplateColumns).toBe('');

      rerender(
        <LanguageProvider>
          <QuickPresetGrid
            presets={categorized}
            categories={categories}
            storeConfig={{ presetCategoryLayout: 'rows', presetGridColumns: '5' }}
            onAddToCart={() => {}}
          />
        </LanguageProvider>
      );
      expect(container.querySelector('.preset-category-groups.is-columns')).toBeNull();
      expect(container.querySelector('.preset-category-section .preset-grid').style.gridTemplateColumns).toBe('repeat(5, 1fr)');
    } finally {
      localStorage.removeItem('pos_preset_category_layout');
    }
  });

  it('hides category chips bar when showCategoryChips is false and keeps all labeled sections visible', () => {
    const { container, rerender } = render(
      <LanguageProvider>
        <QuickPresetGrid
          presets={categorized}
          categories={categories}
          storeConfig={{ showCategoryChips: true }}
          onAddToCart={() => {}}
        />
      </LanguageProvider>
    );
    expect(container.querySelector('.category-bar')).not.toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Nápoje' }));
    expect(container.querySelectorAll('.preset-category-section')).toHaveLength(0);

    rerender(
      <LanguageProvider>
        <QuickPresetGrid
          presets={categorized}
          categories={categories}
          storeConfig={{ showCategoryChips: false }}
          onAddToCart={() => {}}
        />
      </LanguageProvider>
    );
    expect(container.querySelector('.category-bar')).toBeNull();
    expect(container.querySelectorAll('.preset-category-section')).toHaveLength(3);
  });

  it('falls back to row layout when columns mode only has one visible category section', () => {
    const { container } = render(
      <LanguageProvider>
        <QuickPresetGrid
          presets={categorized}
          categories={categories}
          storeConfig={{ presetCategoryLayout: 'columns', presetGridColumns: '4' }}
          onAddToCart={() => {}}
        />
      </LanguageProvider>
    );
    expect(container.querySelector('.preset-category-groups.is-columns')).not.toBeNull();

    fireEvent.change(container.querySelector('.preset-search-input'), { target: { value: 'Rohlík' } });
    expect(container.querySelector('.preset-category-groups.is-columns')).toBeNull();
    expect(container.querySelector('.preset-category-section .preset-grid').style.gridTemplateColumns).toBe('repeat(4, 1fr)');
  });
});
