import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, act } from '@testing-library/react';
import ShutdownModal from '../components/ShutdownModal';
import { LanguageProvider } from '../i18n/LanguageContext';

vi.mock('../api/posApi', async (importOriginal) => ({
  ...(await importOriginal()),
  shutdownBackend: vi.fn().mockResolvedValue({})
}));

const renderModal = (props) => render(
  <LanguageProvider><ShutdownModal pendingCount={0} onClose={() => {}} {...props} /></LanguageProvider>
);
const confirmBtn = () => document.querySelector('[data-tour="shutdown-confirm"]');

describe('ShutdownModal unsent sales', () => {
  it('shows no unsent warning and confirms at once when nothing is unsent', () => {
    renderModal({ unsent: { count: 0, amount: 0 } });
    expect(screen.queryByRole('alert')).toBeNull();
    expect(confirmBtn().disabled).toBe(false);
  });

  it('warns, shows the count and blocks shutdown until acknowledged', () => {
    renderModal({ unsent: { count: 2, amount: 150 } });
    expect(screen.getByRole('alert').textContent).toContain('2');
    expect(confirmBtn().disabled).toBe(true);
    fireEvent.click(screen.getByRole('checkbox'));
    expect(confirmBtn().disabled).toBe(false);
  });

  it('opens the unsent list', () => {
    const onOpenUnsent = vi.fn();
    renderModal({ unsent: { count: 1, amount: 10 }, onOpenUnsent });
    fireEvent.click(screen.getByRole('alert').querySelector('button'));
    expect(onOpenUnsent).toHaveBeenCalled();
  });

  it('done screen does not claim all sales were saved when some are unsent', () => {
    vi.useFakeTimers();
    const closeSpy = vi.spyOn(window, 'close').mockImplementation(() => {});
    renderModal({ unsent: { count: 1, amount: 10 } });
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(confirmBtn());
    act(() => { vi.advanceTimersByTime(500); });
    vi.useRealTimers();
    closeSpy.mockRestore();
    expect(document.body.textContent).not.toContain('Všechny prodeje byly uloženy');
    expect(document.body.textContent).toContain('Neuložené prodeje');
  });
});

describe('unsent-sale delete warnings exist in every language', () => {
  it.each(['cs', 'vi', 'en'])('%s has the strong delete texts with counts', async (lang) => {
    const { translations } = await import('../i18n/translations');
    const d = translations[lang].dialogs;
    expect(d.delete_unsent_sale).toBeTruthy();
    expect(d.purge_sales_unsent).toContain('{n}');
    expect(d.purge_sales_unsent).toContain('{amount}');
    expect(translations[lang].shutdown.unsent_warning).toContain('{n}');
  });
});
