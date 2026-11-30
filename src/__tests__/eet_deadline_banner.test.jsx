import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import Navbar from '../components/Navbar';
import EetDeadlineBanner from '../components/EetDeadlineBanner';
import { LanguageProvider } from '../i18n/LanguageContext';
import { StoreConfigProvider } from '../context/StoreConfigContext';
import { translations } from '../i18n/translations';

const renderNavbar = (props) => render(
  <LanguageProvider>
    <StoreConfigProvider>
      <Navbar activeTab="register" setActiveTab={() => {}} storeConfig={{ eetEnabled: true }} {...props} />
    </StoreConfigProvider>
  </LanguageProvider>
);

const renderBanner = (level, onSend) => render(
  <LanguageProvider><EetDeadlineBanner level={level} onSend={onSend} /></LanguageProvider>
);

describe('EET 48 hour deadline in the navbar (audit M3)', () => {
  it('ok: no banner', () => {
    const { container } = renderBanner('ok');
    expect(container).toBeEmptyDOMElement();
  });

  it('warn: a status banner names the 24 hour mark and the 48 hour deadline', () => {
    renderBanner('warn');
    const banner = screen.getByRole('status');
    expect(banner).toHaveClass('deadline-warn');
    expect(banner.textContent).toContain('24 hodin');
    expect(banner.textContent).toContain('48 hodin');
  });

  it('critical: an alert banner names the 44 hour mark, and its button sends', () => {
    const onSend = vi.fn();
    renderBanner('critical', onSend);
    const banner = screen.getByRole('alert');
    expect(banner.textContent).toContain('44 hodin');
    fireEvent.click(screen.getByRole('button'));
    expect(onSend).toHaveBeenCalled();
  });

  it('the navbar pending badge turns red at critical', () => {
    const { container } = renderNavbar({ pendingCount: 2, deadlineLevel: 'critical' });
    expect(container.querySelector('.nav-badge-sync').style.background).toContain('accent-red');
  });

  it('shows the rejected sales count, and hides it at zero', () => {
    const { container, rerender } = renderNavbar({ rejectedCount: 3 });
    expect(container.querySelector('.nav-badge-rejected')).toHaveTextContent('3');
    rerender(
      <LanguageProvider><StoreConfigProvider>
        <Navbar activeTab="register" setActiveTab={() => {}} storeConfig={{ eetEnabled: true }} rejectedCount={0} />
      </StoreConfigProvider></LanguageProvider>
    );
    expect(container.querySelector('.nav-badge-rejected')).toBeNull();
  });

  it('shows nothing when EET is off', () => {
    const { container } = renderNavbar({ storeConfig: { eetEnabled: false }, pendingCount: 2, rejectedCount: 1 });
    expect(container.querySelector('.nav-badge-sync')).toBeNull();
    expect(container.querySelector('.nav-badge-rejected')).toBeNull();
  });

  it('has the three texts in every language', () => {
    for (const lang of ['cs', 'vi', 'en']) {
      for (const key of ['eet_deadline_warn', 'eet_deadline_critical', 'eet_deadline_send', 'eet_rejected']) {
        expect(translations[lang].nav[key], `${lang}.nav.${key}`).toBeTruthy();
      }
    }
  });
});
