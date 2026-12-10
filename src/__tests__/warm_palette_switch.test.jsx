import React from 'react';
import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { readFileSync } from 'node:fs';
import { LanguageProvider } from '../i18n/LanguageContext.jsx';
import { StoreConfigProvider } from '../context/StoreConfigContext.jsx';
import { ConfirmProvider } from '../context/ConfirmContext.jsx';
import LayoutSection from '../components/settings/LayoutSection.jsx';

const html = document.documentElement;

function renderLayout() {
  return render(
    <LanguageProvider>
      <StoreConfigProvider>
        <ConfirmProvider>
          <LayoutSection config={{}} setConfig={() => {}} saveConfigBatch={() => {}} />
        </ConfirmProvider>
      </StoreConfigProvider>
    </LanguageProvider>
  );
}

const warmCheckbox = () =>
  screen.getByText('Teplé barvy').closest('.settings-toggle-row').querySelector('input[type="checkbox"]');

describe('warm palette switch', () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('lang', 'cs');
    html.removeAttribute('data-palette');
  });

  it('is off by default and turns data-palette on and off, remembered per PC', () => {
    renderLayout();
    const box = warmCheckbox();
    expect(box.checked).toBe(false);

    fireEvent.click(box);
    expect(html.getAttribute('data-palette')).toBe('warm');
    expect(localStorage.getItem('pos_palette')).toBe('warm');

    fireEvent.click(box);
    expect(html.hasAttribute('data-palette')).toBe(false);
    expect(localStorage.getItem('pos_palette')).toBe('classic');
  });

  it('shows the switch on when warm is saved', () => {
    localStorage.setItem('pos_palette', 'warm');
    renderLayout();
    expect(warmCheckbox().checked).toBe(true);
  });

  it('index.html applies the saved palette before React mounts', () => {
    const page = readFileSync('index.html', 'utf8');
    expect(page).toMatch(/pos_palette[\s\S]*data-palette/);
    expect(page.indexOf('pos_palette')).toBeLessThan(page.indexOf('/src/main.jsx'));
  });
});
